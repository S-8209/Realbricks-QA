"""Create the Secondary Market user pool on staging: 5 individual + 5 entity users, each with a bank linked.

    python -m realbricks.Utils.create_pool_users --individual 1 --entity 0 --through onboarded   # try one user
    python -m realbricks.Utils.create_pool_users                                                 # all 10, full flow

Each user goes through: registered -> onboarded -> kyc (admin) -> bank -> transfer (wallet top-up) -> approved (admin).
--through stops after the named step; --amount 0 skips the wallet top-up (transfer and approved).
Progress is saved per user in secondary_pool.json, so a failed run resumes where it stopped.

Email verification skips yopmail (it shows a bot check): the sign-up access token is sent to
GET /api/v1/user/verify-email, which redirects to the same PIN-setup page the activation email links to.
"""
import argparse
import json
import logging
import os
import re
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from realbricks.API.admin_api import AdminAPI
from realbricks.Configs.constants import (
    ADMIN_API_BASE_URL, ADMIN_TOKEN, API_BASE_URL, BASE_URL, LOGIN_URL, ONBOARDING_SUCCESS_URL,
    SIGN_UP_URL, VALID_ENTITY_TYPES,
)
from realbricks.DB.db_connector import DBConnector
from realbricks.Page.add_bank_flow import Add_Bank_flow
from realbricks.Page.portfolio_flow import Portfolio_Cal
from realbricks.Page.sign_up import EntitySignUp, SignUp
from realbricks.test_data.entity_sign_up_data import ENTITY_BASE_USER
from realbricks.test_data.sign_up_data import _BASE_USER

logger = logging.getLogger(__name__)

POOL_FILE = Path(__file__).parents[1] / "test_data" / "secondary_pool.json"
STEPS = ("registered", "onboarded", "kyc", "bank", "transfer", "approved")
INDIVIDUAL, ENTITY = "individual", "entity"
EMAIL_PREFIX = {INDIVIDUAL: "smpool", ENTITY: "smentity"}

# The sign-up form only accepts letters in names, so pool users get a word instead of a number
WORDS = ("Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliet")


def pool_email(kind: str, n: int) -> str:
    return f"{EMAIL_PREFIX[kind]}{n:02d}@yopmail.com"


def pool_user(kind: str, n: int) -> dict:
    base = ENTITY_BASE_USER if kind == ENTITY else _BASE_USER
    user = {**base, "first_name": "Pool", "last_name": WORDS[n - 1], "email": pool_email(kind, n)}
    if kind == ENTITY:
        user["entity_name"] = f"Pool {WORDS[n - 1]} Holdings"
        user["entity_type"] = VALID_ENTITY_TYPES[(n - 1) % len(VALID_ENTITY_TYPES)]
    return user


# ── Progress file ──

def load_pool() -> dict:
    return json.loads(POOL_FILE.read_text()) if POOL_FILE.exists() else {}


def save_step(email: str, step: str, kind: str = None) -> None:
    pool = load_pool()
    entry = pool.setdefault(email, {"password": _BASE_USER["password"], "pin": _BASE_USER["pin"], "steps": []})
    if kind:
        entry["type"] = kind
    if step not in entry["steps"]:
        entry["steps"].append(step)
    POOL_FILE.write_text(json.dumps(pool, indent=2) + "\n")


def done(email: str, step: str) -> bool:
    return step in load_pool().get(email, {}).get("steps", [])


# ── Browser steps ──

def register(page, user: dict, kind: str) -> str | None:
    """Submit the sign-up form. Returns the access token, or None if the email is already registered."""
    page.goto(SIGN_UP_URL)
    if kind == ENTITY:
        sign = EntitySignUp(page, user)
        sign.select_entity_account_type()
        sign.entity_details()
    else:
        sign = SignUp(page, user)
        sign.sign_up()
    with page.expect_response(lambda r: "/auth/signup" in r.url) as response_info:
        sign.submit_sign_up(wait_for_confirmation=False)
    response = response_info.value
    if response.ok:
        return response.json()["data"]["accessToken"]
    message = (response.json() or {}).get("message", "")
    assert "already" in message.lower(), f"Sign-up failed: {response.status} {message}"
    logger.info(f"{user['email']} is already registered")
    return None


def login_token(page, user: dict) -> str:
    """Access token from a UI login (works for users that have not verified their email yet)."""
    page.goto(LOGIN_URL)
    page.locator("#email").fill(user["email"])
    page.locator("#password").fill(user["password"])
    with page.expect_response(lambda r: "/api/v1/login" in r.url and r.request.method == "POST") as response_info:
        page.get_by_role("button", name="Log in").click()
    response = response_info.value
    assert response.ok, f"Login failed for {user['email']}: {response.status} {response.text()}"
    return response.json()["data"]["accessToken"]


def onboard(page, user: dict, kind: str, token: str):
    """Verify the email, set the PIN and finish onboarding. Returns the logged-in tab."""
    verify = page.context.request.get(
        f"{API_BASE_URL}/api/v1/user/verify-email", params={"token": token}, max_redirects=0
    )
    assert verify.status == 302, f"verify-email gave {verify.status}: {verify.text()[:200]}"
    # Once verified, a normal login routes a user without a PIN straight to PIN setup. That also works
    # for users verified earlier, where verify-email only redirects to a bare /sign-up page.
    login_token(page, user)
    page.wait_for_url(re.compile(r"/sign-up/createpin"), timeout=30_000)

    sign = EntitySignUp(page, user) if kind == ENTITY else SignUp(page, user)
    sign.u, sign.np = user, page
    sign.pin_setup()
    if kind == ENTITY:
        sign.entity_kyb_upload()
        sign.entity_address()
        sign.entity_kyc()
    else:
        sign.user_onboarding()
    sign.Investment_range()
    # The "link bank" page only shows up once the account is verified, which here needs an admin step,
    # so don't insist on it: give the app a moment to save the onboarding, then go home.
    try:
        page.wait_for_url(ONBOARDING_SUCCESS_URL, timeout=15_000)
    except PlaywrightTimeout:
        logger.info("Link-bank page not shown after onboarding (account awaiting verification)")
    page.goto(BASE_URL)
    return page


def link_bank(page) -> None:
    bank = Add_Bank_flow(page)
    bank.add_bank_navigation()
    bank.add_bank_flow()


def request_wallet_transfer(page, amount: str) -> None:
    portfolio = Portfolio_Cal(page)
    portfolio.portfolio_navigation()
    portfolio.bank_to_wallet_transfer(amount)


# ── Admin steps ──

def kyc_user(admin: AdminAPI, email: str, kind: str) -> None:
    user = admin.find_user(email)
    assert user, f"{email} not found in the admin user list"
    user_id = user.get("userId", user.get("id"))   # the admin list names the id 'userId'
    if kind == ENTITY:
        admin.kyb_approve(user_id)
    admin.manual_kyc(user_id)


def approve_wallet_transfer(admin: AdminAPI, email: str) -> None:
    """Approve every pending transfer of this user (each pool user only ever has the one top-up)."""
    pending = admin.pending_transfers(email)
    assert pending, f"No pending transfer found for {email}"
    for transfer in pending:
        admin.approve_transfer(transfer["id"])


# ── One user, start to finish ──

def create_user(browser, kind: str, n: int, amount: str, admin, through: str) -> None:
    user = pool_user(kind, n)
    email = user["email"]
    last = STEPS.index(through)
    todo = [
        step for i, step in enumerate(STEPS)
        if i <= last and not done(email, step) and not (amount == "0" and step in ("transfer", "approved"))
    ]
    if not todo:
        logger.info(f"{email}: nothing to do up to '{through}'")
        return

    ctx = browser.new_context()
    try:
        page = ctx.new_page()
        token = register(page, user, kind) if "registered" in todo else None
        if "registered" in todo:
            save_step(email, "registered", kind)
        if "onboarded" in todo:
            page = onboard(page, user, kind, token or login_token(page, user))
            save_step(email, "onboarded", kind)
        elif any(step in todo for step in ("bank", "transfer")):
            from realbricks.conftest import _login
            page = _login(page, user)

        if "kyc" in todo:
            kyc_user(admin, email, kind)
            save_step(email, "kyc", kind)
        if "bank" in todo:
            page.reload()    # pick up the verified status after the admin step
            link_bank(page)
            save_step(email, "bank", kind)
        if "transfer" in todo:
            request_wallet_transfer(page, amount)
            save_step(email, "transfer", kind)
        if "approved" in todo:
            approve_wallet_transfer(admin, email)
            save_step(email, "approved", kind)
        logger.info(f"{email}: steps done {load_pool().get(email, {}).get('steps')}")
    finally:
        ctx.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--individual", type=int, default=5, help="how many individual users (smpool01..)")
    parser.add_argument("--entity", type=int, default=5, help="how many entity users (smentity01..)")
    parser.add_argument("--through", choices=STEPS, default="approved", help="stop after this step")
    parser.add_argument("--amount", default="10000", help="wallet top-up per user in dollars; 0 skips it")
    args = parser.parse_args()

    admin, db = None, None
    needs_admin = STEPS.index(args.through) >= STEPS.index("kyc")
    try:
        with sync_playwright() as p:
            if needs_admin:
                db = None if ADMIN_TOKEN else DBConnector()    # the admin login reads its OTP from the DB
                admin = AdminAPI(p.request.new_context(base_url=ADMIN_API_BASE_URL), db)
                admin.login()
            browser = p.chromium.launch(headless=os.getenv("HEADLESS", "true").lower() == "true")
            for kind, count in ((INDIVIDUAL, args.individual), (ENTITY, args.entity)):
                for n in range(1, count + 1):
                    create_user(browser, kind, n, args.amount, admin, args.through)
            browser.close()
    finally:
        if db:
            db.close()
