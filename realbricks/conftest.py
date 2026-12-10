import os
import pytest
import logging
import requests
from playwright.sync_api import sync_playwright, Page, expect
from realbricks.Page.bank_page import PaymentMethodsPage
from realbricks.Page.login_flow import login_User
from realbricks.Page.sign_up import SignUp
from realbricks.DB.db_connector import DBConnector
from realbricks.API.admin_api import AdminAPI
from realbricks.Utils.utils import _random_email
from realbricks.test_data.sign_up_data import valid_sign_Up_details, VALID_ENTITY_SIGNUP_DETAIL
from realbricks.test_data.secondary_trade_data import TRADER_A, TRADER_B
from realbricks.Configs.constants import (
    INITIAL_MARKETPLACE_URL, SIGN_UP_URL, TIMEOUT_LONG, API_BASE_URL, QA_USER, NEW_USER, LOGIN_URL, ADMIN_API_BASE_URL,
    Insufficient_balance_user, B_T_USER, SPARE_SECONDARY_USER, EMPTY_PORTFOLIO_USER, SELLER_USER,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


@pytest.fixture(autouse=True)
def clear_cache_before_signup_smoke(request):
    """Staging allows about 5 sign-up requests per IP, and the sign-up smoke set sends more. Clear the backend cache
    (which holds that limit) before each sign-up smoke test. It is shared, so this only runs for sign-up smoke tests."""
    if request.node.get_closest_marker("smoke") and "sign" in request.module.__name__:
        try:
            requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
        except requests.RequestException:
            logger.warning("Could not clear the staging cache before a sign-up smoke test")


# ── Browser / context / page ──────────────────────────────────────────────────
@pytest.fixture(scope="session")
def browser():
    """Launch browser once for the entire test session (env-driven headless/slow_mo)."""
    headless = os.getenv("HEADLESS", "false").lower() == "true"
    slow_mo = int(os.getenv("SLOW_MO", "0" if headless else "50"))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, slow_mo=slow_mo)
        logger.info(f"Browser launched (headless={headless}, slow_mo={slow_mo})")
        yield browser
        browser.close()
        logger.info("Browser closed")


@pytest.fixture(scope="function")
def context(browser):
    ctx = browser.new_context()
    logger.info("Browser context created")
    yield ctx
    ctx.close()
    logger.info("Browser context closed")


@pytest.fixture(scope="function")
def page(context) -> Page:
    page = context.new_page()
    logger.info("New page opened")
    yield page
    page.close()
    logger.info("Page closed")


# ── Shared login helper (one copy, used by every logged-in fixture) ───────────
def _login(page: Page, user: dict) -> Page:
    """Log in through the Login page object."""
    logger.info(f"Logging in as: {user['email']}")
    login = login_User(page, user)
    login.Open()
    login.Login()
    login.login_button()
    login.OTP()
    logger.info("Login successful")
    return page


# ── Logged-in fixtures ────────────────────────────────────────────────────────
@pytest.fixture(scope="function")
def logged_in_page(page) -> Page:
    return _login(page, QA_USER)


@pytest.fixture(scope="function")
def user_for_every_transaction(page) -> Page:
    return _login(page, B_T_USER)


@pytest.fixture(scope="function")
def Newly_created_user(page) -> Page:
    return _login(page, NEW_USER)


@pytest.fixture(scope="function")
def user_with_insufficient_balance(page) -> Page:
    return _login(page, Insufficient_balance_user)


@pytest.fixture(scope="function")
def secondary_non_mutating_user(page) -> Page:
    """For Secondary Market tests that only check REJECTIONS — never completes a trade."""
    return _login(page, SPARE_SECONDARY_USER)


@pytest.fixture
def fresh_context(browser):
    """A clean browser context for sign-up flows. CLEAR_STAGING_CACHE=1 lifts staging's sign-up rate limit first."""
    if os.getenv("CLEAR_STAGING_CACHE") == "1":
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
    context = browser.new_context(viewport={"width": 1280, "height": 1000})
    page = context.new_page()
    page.set_default_timeout(60_000)
    yield page
    context.close()


@pytest.fixture(scope="function")
def empty_portfolio_user(page) -> Page:
    """Brand-new account: no orders, no assets."""
    return _login(page, EMPTY_PORTFOLIO_USER)


@pytest.fixture(scope="function")
def secondary_seller_user(page) -> Page:
    """Holds Woodside shares; for the Secondary Market sell smoke test."""
    return _login(page, SELLER_USER)


# ── Secondary Market trading pair ─────────────────────────────────────────────
@pytest.fixture(scope="function")
def trading_pair(browser):
    """Seller and buyer, each in their own isolated browser context (separate sessions)."""
    contexts = []
    pages = {}
    for role, user in (("seller", TRADER_A), ("buyer", TRADER_B)):
        ctx = browser.new_context()
        contexts.append(ctx)
        pages[role] = _login(ctx.new_page(), user)
    yield pages
    for ctx in contexts:
        ctx.close()


def _new_bank_user(browser, request):
    """A new, onboarded individual account with no bank, on the marketplace page. `.test_email` holds its address."""
    # A smoke run sends several sign-ups in a row, so lift the sign-up limit first, as the sign-up smoke tests do
    if os.getenv("CLEAR_STAGING_CACHE") == "1" or "smoke" in (request.config.getoption("-m") or ""):
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
    context = browser.new_context(viewport={"width": 1280, "height": 1000})
    page = context.new_page()
    page.set_default_timeout(60_000)
    user = {**valid_sign_Up_details, "email": _random_email("bk")}
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = SignUp(page, user)
    sign.sign_up()
    with page.expect_response(lambda r: "/auth/signup" in r.url and r.request.method == "POST") as info:
        sign.loc_button_sign_up.click()
    if info.value.status == 429:
        context.close()
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    assert info.value.status == 201, f"sign-up gave {info.value.status}"
    sign.email_verification()
    sign.pin_setup()
    sign.user_onboarding()
    sign.Investment_range()
    sign.skip_add_bank()
    expect(sign.np).to_have_url(INITIAL_MARKETPLACE_URL, timeout=TIMEOUT_LONG)
    sign.np.test_email = user["email"]   # the DB-backed bank tests find the account by it
    yield sign.np
    context.close()


@pytest.fixture(scope="module")
def bank_user(browser, request):
    yield from _new_bank_user(browser, request)


@pytest.fixture(scope="module")
def second_bank_user(browser, request):
    """Another new account like bank_user, for the module that needs a second one (its cases consume banks)."""
    yield from _new_bank_user(browser, request)


@pytest.fixture
def payments(bank_user) -> PaymentMethodsPage:
    return PaymentMethodsPage(bank_user).open()


@pytest.fixture(scope="function")
def db_client():
    """DB connection (SSH tunnel + Postgres), closed automatically after the test."""
    db = DBConnector()
    yield db
    db.close()


@pytest.fixture(scope="function")
def aged_trading_pair(db_client):
    """Age every Primary purchase for both trading accounts so neither is blocked by the hold."""
    for user in (TRADER_A, TRADER_B):
        orders = db_client.fetch_all(
            '''SELECT id FROM public."PrimaryBuyOrder"
            WHERE "userId" = %s AND "deletedAt" IS NULL;''',
            (user["user_id"],)
        )
        assert orders, f"No Primary orders found for {user['email']}, nothing to age"

        for order in orders:
            db_client.backdate_purchase(user["user_id"], order["id"], days_back=61)
        # Shares bought on the Secondary Market carry the same resale hold
        db_client.backdate_secondary_purchases(user["user_id"])


@pytest.fixture(scope="function")
def admin_api(browser, db_client):
    """Logged-in admin API client. Logs in at setup so missing creds fail before any order is placed.
    The admin login has an OTP step, read from the DB via db_client."""
    ctx = browser.new_context(base_url=ADMIN_API_BASE_URL)
    api = AdminAPI(ctx.request, db_client)
    api.login()
    yield api
    ctx.close()

# ── Sign up / entity fixtures ─────────────────────────────────────────────────
@pytest.fixture(scope="function")
def sign_up_page(page) -> Page:
    logger.info(f"Navigating to sign up: {SIGN_UP_URL}")
    page.goto(SIGN_UP_URL)
    return page


@pytest.fixture(scope="function")
def default_user():
    user = valid_sign_Up_details.copy()
    user["email"] = _random_email()  # fresh random email per test
    return user


@pytest.fixture(scope="function")
def entity_signup():
    user = VALID_ENTITY_SIGNUP_DETAIL.copy()
    user["email"] = _random_email()
    return user


@pytest.fixture(scope="function")
def login_page(page) -> Page:
    page.goto(LOGIN_URL)
    return page


@pytest.fixture(scope="function")
def login_page_redirection(page):
    page.goto(LOGIN_URL)
    return page


# ── Screenshot on failure ─────────────────────────────────────────────────────
@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Take screenshot automatically when a test fails."""
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" and rep.failed:
        pages = {}
        single = item.funcargs.get("page") or item.funcargs.get("logged_in_page")
        if single:
            pages[item.name] = single
        for role, pg in (item.funcargs.get("trading_pair") or {}).items():
            pages[f"{item.name}_{role}"] = pg   # one screenshot per trader
        profile = item.funcargs.get("profile")
        if profile:
            pages[item.name] = profile.page

        for name, pg in pages.items():
            screenshot_path = f"screenshots/{name}.png"
            try:
                pg.screenshot(path=screenshot_path)
                logger.info(f"Screenshot saved: {screenshot_path}")
            except Exception as e:
                logger.warning(f"Screenshot failed: {e}")

# Folders under realbricks/test that are not part of the regression suite. They are collected only when named on the
# command line (pytest realbricks/test/investigations) or when INCLUDE_INVESTIGATIONS=1.
_NOT_IN_DEFAULT_RUN = ("investigations", "scratch")


def pytest_ignore_collect(collection_path, config):
    if os.environ.get("INCLUDE_INVESTIGATIONS") == "1" or collection_path.name not in _NOT_IN_DEFAULT_RUN:
        return None
    if collection_path.parent.name != "test":
        return None
    named = [a.replace("\\", "/") for a in config.invocation_params.args]
    return not any(f"/{collection_path.name}" in a or a.startswith(collection_path.name) for a in named)


def pytest_addoption(parser):
    parser.addoption("--ticket", action="store", default=None, help="run only tests marked with this ticket, e.g. RDS-1096")


@pytest.hookimpl(tryfirst=True)  # before xdist reads the group markers
def pytest_collection_modifyitems(config, items):
    """Tag every test with area_<folder> from the folder it lives in (realbricks/test/<area>/...); apply --ticket."""
    wanted = config.getoption("--ticket")
    if wanted:
        keep, drop = [], []
        for item in items:
            ids = {a for m in item.iter_markers("ticket") for a in m.args}
            (keep if wanted.upper() in ids else drop).append(item)
        items[:] = keep
        config.hook.pytest_deselected(items=drop)
    for item in items:
        parts = item.path.parts
        if "test" in parts[:-1]:
            area = parts[parts.index("test") + 1]
            if area != item.path.name:
                item.add_marker(getattr(pytest.mark, f"area_{area}"))
            if area == "admin":
                # One shared admin login: running these on several workers at once makes the admin pages time out.
                # Takes effect with `-n N --dist loadgroup`.
                item.add_marker(pytest.mark.xdist_group("admin"))
