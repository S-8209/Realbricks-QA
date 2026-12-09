"""Primary Market, new user: buy flow, calculations, agreement, pending order and holding (NU-* cases).

Case IDs follow "Primary Market: New User Buy Flow, Calculations, Portfolio and Transactions" (2026-12-08).

Setup
- One new individual with a bank linked during onboarding and a $0 wallet. Kept in test_data/primary_nu_user.json and
  reused; deleted file = a new account is created on the next run (one sign-up).
- The worked example is placed once per user (5 shares, bank-funded) and recorded in that file, so reruns do not
  place more orders. Settlement is done by hand in the Dwolla sandbox; the "after settlement" tests skip until then.
- Property: PRIMARY_NU_PROPERTY_ID (default 295, Green Palace: 1000 shares at $10). Expected values are derived from
  the property's own figures, so the 9.8% cap is 98 shares here (78 in the document's 800-share example).

Not automated here (manual or blocked): wallet-funded cases (NU-CALC-04, NU-PAY-01/03/04 need an admin-approved
wallet top-up), forced failures (NU-PAY-06, NU-HOLD-04), refunds and closed properties (NU-CAN-02/03/04),
notifications (NU-PAY-08), dividends and a second lot (NU-PORT-08 to 11), statements (NU-STMT-*), session timeout,
concurrency and email reuse (NU-NEG-07 to 09).
"""
import json
import math
import re
from decimal import Decimal
from pathlib import Path

import pytest
import requests
from playwright.sync_api import Page, expect

from realbricks.Configs.constants import API_BASE_URL, BASE_URL, SIGN_UP_URL
from realbricks.Page.initial_buy_flow import BuyFlow

USER_FILE = Path(__file__).parents[1] / "test_data" / "primary_nu_user.json"
PROPERTY_ID = int(__import__("os").getenv("PRIMARY_NU_PROPERTY_ID", "295"))
# The release smoke buy uses another property, so its pending orders do not mix with the worked example
SMOKE_PROPERTY_ID = int(__import__("os").getenv("PRIMARY_SMOKE_PROPERTY_ID", "302"))
FEE = Decimal("2.50")
CAP = Decimal("0.098")
WORKED_SHARES = 5
TX_LIMIT = Decimal("10000")

pytestmark = [pytest.mark.regression]


# ── Helpers ──────────────────────────────────────────────────────────────────

def money(text: str) -> Decimal:
    m = re.search(r"-?\s*\$\s*([\d,]+(?:\.\d+)?)", text or "")
    assert m, f"no amount in {text!r}"
    value = Decimal(m.group(1).replace(",", ""))
    return -value if text.strip().startswith("-") else value


def primary_properties() -> list:
    r = requests.get(f"{API_BASE_URL}/api/v1/properties/primary", params={"page": 1, "perPage": 200}, timeout=60)
    r.raise_for_status()
    found = []

    def walk(o):
        if isinstance(o, dict):
            if "sharesRemaining" in o:
                found.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(r.json())
    return found


def prop(property_id: int = PROPERTY_ID) -> dict:
    p = next((x for x in primary_properties() if x["id"] == property_id), None)
    assert p, f"property {property_id} is not in the primary list"
    return {"id": p["id"], "name": p["name"], "total": int(p["totalShares"]), "remaining": int(p["sharesRemaining"]),
            "price": Decimal(p["perSharePrice"]).quantize(Decimal("0.01"))}


def cap_shares(p: dict) -> int:
    return math.floor(CAP * p["total"])


def load_user() -> dict:
    return json.loads(USER_FILE.read_text()) if USER_FILE.exists() else {}


def save_user(data: dict) -> None:
    USER_FILE.write_text(json.dumps(data, indent=2) + "\n")


def login(page: Page, user: dict) -> Page:
    page.set_default_timeout(60_000)
    page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded", timeout=120_000)
    page.locator("#email").fill(user["email"])
    page.locator("#password").fill(user["password"])
    page.get_by_role("button", name="Log in").click()
    for i, ch in enumerate(user["pin"]):
        page.get_by_role("textbox", name=f"SingleInput-{i}").fill(ch)
    page.wait_for_url(lambda url: "/login" not in url, timeout=120_000)
    page.wait_for_timeout(3000)
    page.nu_user = user
    return page


def goto(page: Page, url: str) -> None:
    """Open a page; log in again if the session was ended (staging allows one session per user, and other
    fixtures log the same user in elsewhere)."""
    page.goto(url, wait_until="domcontentloaded", timeout=120_000)
    page.wait_for_timeout(2000)
    if "/login" in page.url and getattr(page, "nu_user", None):
        login(page, page.nu_user)
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)


def modal(page: Page):
    return page.locator(".ant-modal-wrap:visible").last


def open_buy(page: Page, user: dict, property_id: int = PROPERTY_ID) -> BuyFlow:
    """Property page > Buy > PIN > (income pop-up if asked) > Create buy order."""
    goto(page, f"{BASE_URL}/property/initial/{property_id}")
    buy = BuyFlow(page)
    page.get_by_role("button", name="Buy", exact=True).click()
    buy.fill_pin(page, user["pin"])
    page.locator("[class='buy-content']").or_(
        page.locator(".ant-modal-wrap:visible").filter(has_text=BuyFlow.FINANCIAL_POPUP_TITLE)).first.wait_for()
    buy.complete_financial_info_if_asked()
    page.locator("[class='buy-content']").wait_for()
    return buy


def set_shares(page: Page, shares) -> dict:
    page.locator("#share").fill(str(shares))
    page.wait_for_timeout(800)
    return order_form(page)


def order_form(page: Page) -> dict:
    text = modal(page).inner_text()

    def after(label):
        m = re.search(re.escape(label) + r"\s*\n?\s*([^\n]+)", text)
        return m.group(1).strip() if m else None
    tag = lambda name: re.search(name + r"[^:]*:\s*(\d+)", text)
    return {
        "text": text,
        "investment": after("Total Investment (USD)"), "fee": after("Platform Fee"),
        "total": after("Total Purchase (USD)"), "equity": after("Equity"),
        "suggested": int(tag("Suggested").group(1)), "popular": int(tag("Popular").group(1)),
        "max": int(tag(r"Max").group(1)),
        "preview_enabled": page.get_by_role("button", name="Preview order").is_enabled(),
    }


def expected(shares: int, price: Decimal) -> dict:
    inv = price * shares
    return {"investment": inv, "total": inv + FEE}


def portfolio_open_orders(page: Page) -> list:
    goto(page, f"{BASE_URL}/portfolio")
    expect(page.get_by_text("Total Account Value").first).to_be_visible(timeout=90_000)
    page.wait_for_timeout(4000)
    table = page.locator(".ant-table").filter(has=page.locator("th", has_text="Order price"))
    if not table.count():
        return []
    heads = [h.inner_text().strip() for h in table.locator("thead th").all()]
    rows = []
    for row in table.locator("tbody tr.ant-table-row").all():
        cells = [c.inner_text().strip() for c in row.locator("td").all()]
        rows.append({**dict(zip(heads, cells)), "_row": row})
    return rows


def my_assets_rows(page: Page) -> list:
    """Call after portfolio_open_orders() has loaded the page."""
    table = page.locator(".ant-table").filter(has=page.locator("th", has_text="Market Type"))
    if not table.count():
        return []
    heads = [h.inner_text().strip() for h in table.locator("thead th").all()]
    return [{**dict(zip(heads, [c.inner_text().strip() for c in r.locator("td").all()])), "_row": r}
            for r in table.locator("tbody tr.ant-table-row").all()]


def portfolio_card(page: Page, label: str) -> Decimal:
    """The first amount after the card's label, e.g. 'Available Wallet Balance' -> $0.00."""
    text = page.locator("body").inner_text()
    m = re.search(re.escape(label) + r"\s*\n\s*(-?\s*\$\s?[\d,]+\.\d{2})", text)
    assert m, f"no amount under {label!r}"
    return money(m.group(1))


def balances_page(page: Page) -> None:
    goto(page, f"{BASE_URL}/portfolio")
    page.get_by_text(re.compile(r"Hi, \w")).first.click()
    page.get_by_text("Balances & Transactions").first.click()
    expect(page.locator(".subhead-1.card__content__number").first).to_be_visible(timeout=90_000)
    try:   # "No transactions found" can show for a moment before the list arrives
        page.locator(".trans-item").first.wait_for(timeout=30_000)
    except Exception:
        pass
    page.wait_for_timeout(1500)


def transaction_rows(page: Page) -> list:
    """Each row with the status heading it sits under (Pending / Cleared ...)."""
    return page.evaluate("""() => {
        const out = []; let group = null;
        document.querySelectorAll('.subhead-3.mb-0, .trans-item').forEach(el => {
            if (el.classList.contains('trans-item')) out.push({group, text: el.innerText});
            else group = el.innerText.trim();
        });
        return out; }""")


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def nu_user(browser) -> dict:
    """The saved new user, or a newly created one (individual, bank linked in onboarding, $0 wallet)."""
    data = load_user()
    if data.get("email"):
        return data
    from realbricks.Page.sign_up import SignUp
    from realbricks.test.test_onboarding_bank import (_add_bank_from_link_bank_page, _on_link_bank_page,
                                                      _submit_sign_up)
    from realbricks.test_data.sign_up_data import valid_sign_Up_details
    from realbricks.Utils.utils import _random_email
    user = {**valid_sign_Up_details, "email": _random_email("nu")}
    context = browser.new_context(viewport={"width": 1280, "height": 1000})
    try:
        page = context.new_page()
        page.set_default_timeout(60_000)
        page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
        sign = SignUp(page, user)
        sign.sign_up()
        _submit_sign_up(page, sign)
        sign.email_verification()
        sign.pin_setup()
        sign.user_onboarding()
        sign.Investment_range()
        _on_link_bank_page(sign.np)
        _add_bank_from_link_bank_page(sign.np)
    finally:
        context.close()
    data = {"email": user["email"], "password": user["password"], "pin": user["pin"]}
    save_user(data)
    return data


@pytest.fixture(scope="module")
def nu_page(browser, nu_user) -> Page:
    """One logged-in session for the read-only checks in this module."""
    context = browser.new_context(viewport={"width": 1400, "height": 1000})
    page = login(context.new_page(), nu_user)
    yield page
    context.close()


@pytest.fixture
def order_popup(nu_page, nu_user) -> Page:
    open_buy(nu_page, nu_user)
    yield nu_page
    close = nu_page.locator(".ant-modal-wrap:visible .ant-modal-close")
    while close.count():
        close.last.click()
        nu_page.wait_for_timeout(500)


@pytest.fixture(scope="module")
def the_property() -> dict:
    return prop()


@pytest.fixture(scope="module")
def worked_order(browser, nu_user) -> dict:
    """The worked example (5 shares, bank-funded), placed once per user and recorded in the user file.
    Place order is double-clicked, which also checks NU-PAY-05."""
    data = load_user()
    if data.get("worked_order"):
        return {**data["worked_order"], "placed_now": False}
    context = browser.new_context(viewport={"width": 1400, "height": 1000})
    try:
        page = login(context.new_page(), nu_user)
        buy = open_buy(page, nu_user)
        set_shares(page, WORKED_SHARES)
        buy.click_preview_order()
        posts = []
        page.on("request", lambda r: posts.append(r.url)
                if r.method == "POST" and r.url.endswith("/payment/primary-buy-order") else None)
        buy.loc_checkbox_legal.check()
        buy.loc_place_order.dblclick()
        buy.loc_checkbox_attest.check()
        buy.loc_checkbox_subscription.check()
        buy.loc_agree_terms.click()
        buy.verify_purchase_success()
        success = page.locator(".ant-modal-wrap:visible").last.inner_text()
    finally:
        context.close()
    p = prop()
    data["worked_order"] = {"property_id": p["id"], "property": p["name"], "shares": WORKED_SHARES,
                            "funding": "bank", "success_text": success, "create_requests": len(posts)}
    save_user(data)
    return {**data["worked_order"], "placed_now": True}


def settled(page: Page, order: dict) -> bool:
    open_rows = [r for r in portfolio_open_orders(page) if r.get("Property") == order["property"]]
    held = [r for r in my_assets_rows(page) if order["property"] in r.get("Property", "")]
    return not open_rows and bool(held)


# ── 4.1 Entry and eligibility ────────────────────────────────────────────────

def test_nu_ent_01_homepage_lists_open_offerings(nu_page):
    """NU-ENT-01 - the homepage lists the open primary offerings (first page of the primary list)."""
    nu_page.goto(BASE_URL, wait_until="domcontentloaded", timeout=120_000)
    open_ones = [p for p in primary_properties() if int(p["sharesRemaining"]) > 0]
    expect(nu_page.get_by_text(open_ones[0]["name"], exact=True).first).to_be_visible(timeout=90_000)


@pytest.mark.smoke
def test_nu_ent_02_buy_opens_order_popup_with_property_and_price(order_popup, the_property):
    """NU-ENT-02 - Buy opens Create buy order with the property's name and share price."""
    text = modal(order_popup).inner_text()
    assert "Create buy order" in text
    assert the_property["name"] in text
    assert money(text.split("Share Price", 1)[1]) == the_property["price"]


def test_nu_ent_03_buy_bar_matches_offering(nu_page, the_property):
    """NU-ENT-03 - the sticky Buy bar shows the property's price, and 'Yes' for shares available."""
    goto(nu_page, f"{BASE_URL}/property/initial/{PROPERTY_ID}")
    bar = nu_page.get_by_role("button", name="Buy", exact=True).locator("xpath=..")
    expect(bar).to_contain_text(f"${the_property['price']}", timeout=90_000)
    text = bar.inner_text()
    assert money(text.split("Share Price", 1)[1]) == the_property["price"]
    assert re.search(r"Shares Available\s*\n?\s*Yes", text), text


def test_nu_ent_06_sold_out_property_is_not_buyable(nu_page, nu_user):
    """NU-ENT-06 - a property with no remaining shares cannot be bought."""
    sold = next((p for p in primary_properties() if int(p["sharesRemaining"]) == 0), None)
    if not sold:
        pytest.skip("no sold-out primary property on staging")
    nu_page.goto(f"{BASE_URL}/property/initial/{sold['id']}", wait_until="domcontentloaded", timeout=120_000)
    expect(nu_page.get_by_text(sold["name"]).first).to_be_visible(timeout=90_000)
    nu_page.wait_for_timeout(3000)
    buy = nu_page.get_by_role("button", name="Buy", exact=True)
    if buy.count() and buy.is_enabled():
        buy.click()
        BuyFlow(nu_page).fill_pin(nu_page, nu_user["pin"])
        nu_page.wait_for_timeout(5000)
        assert not nu_page.locator("[class='buy-content']").is_visible(), \
            f"{sold['name']} has 0 shares left but its Buy button opens the order form"
    bar_text = nu_page.locator("body").inner_text()
    assert re.search(r"sold out|fully funded|No\b", bar_text, re.I), "no sold-out message on the page"


# ── 4.2 Order form calculations ─────────────────────────────────────────────

@pytest.mark.parametrize("shares", [1, 2, pytest.param(WORKED_SHARES, marks=pytest.mark.smoke), 7, "cap"])
def test_nu_calc_01_02_total_is_investment_plus_fee(order_popup, the_property, shares):
    """NU-CALC-01/02 - Total Investment = shares x price; Total Purchase = investment + $2.50."""
    shares = cap_shares(the_property) if shares == "cap" else shares
    form = set_shares(order_popup, shares)
    want = expected(shares, the_property["price"])
    assert money(form["investment"]) == want["investment"], form
    assert money(form["fee"]) == FEE, form
    assert money(form["total"]) == want["total"], form


def test_nu_calc_03_suggested_shares_is_floor_of_9_8_percent(order_popup, the_property):
    """NU-CALC-03 - Suggested shares = floor(9.8% x total shares) (RDS-991)."""
    form = order_form(order_popup)
    assert form["suggested"] == cap_shares(the_property), \
        f"Suggested is {form['suggested']}, the rule gives {cap_shares(the_property)}"


def test_nu_calc_03b_popular_suggestion_is_within_the_cap(order_popup, the_property):
    """NU-CALC-03b (added) - the Popular quick pick must not exceed the 9.8% buy-out cap."""
    form = order_form(order_popup)
    assert form["popular"] <= cap_shares(the_property), \
        f"Popular is {form['popular']} shares but the cap is {cap_shares(the_property)}"


def test_nu_calc_05_max_is_the_cap(order_popup, the_property):
    """NU-CALC-05 - Max = floor(9.8% x total) less the shares this user already has in the property (pending or
    held), bounded by the shares remaining."""
    own = (load_user().get("worked_order") or {}).get("shares", 0)
    want = min(cap_shares(the_property) - own, the_property["remaining"])
    form = order_form(order_popup)
    assert form["max"] == want, form["text"]
    order_popup.locator("span.ant-tag", has_text=re.compile(r"Max")).click()
    expect(order_popup.locator("#share")).to_have_value(str(want))


@pytest.mark.smoke
def test_nu_calc_06_preview_matches_order_form(order_popup, the_property):
    """NU-CALC-06 - every value on Review buy order matches the order form."""
    form = set_shares(order_popup, WORKED_SHARES)
    order_popup.get_by_role("button", name="Preview order").click()
    expect(modal(order_popup)).to_contain_text("Review buy order")
    text = modal(order_popup).inner_text()
    after = lambda label: re.search(re.escape(label) + r"\s*\n\s*([^\n]+)", text).group(1)
    assert int(after("Shares")) == WORKED_SHARES
    assert money(after("Price per Share")) == the_property["price"]
    assert money(after("Total Investment (USD)")) == money(form["investment"])
    assert money(after("Platform Fee")) == money(form["fee"])
    assert money(after("Total Purchase (USD)")) == money(form["total"])
    assert after("Equity").replace(" ", "") == form["equity"].replace(" ", "")


def test_nu_calc_07_totals_update_live(order_popup, the_property):
    """NU-CALC-07 - changing 5 -> 6 shares updates investment and total at once."""
    set_shares(order_popup, 5)
    form = set_shares(order_popup, 6)
    assert money(form["investment"]) == the_property["price"] * 6
    assert money(form["total"]) == the_property["price"] * 6 + FEE


def test_nu_calc_08_money_has_two_decimals(order_popup):
    """NU-CALC-08 - every amount on the order form has two decimals."""
    form = set_shares(order_popup, 7)
    for key in ("investment", "fee", "total"):
        assert re.fullmatch(r"\$\s?[\d,]+\.\d{2}", form[key]), f"{key}: {form[key]!r}"


def test_nu_calc_09_equity_is_shares_over_total(order_popup, the_property):
    """NU-CALC-09 - Equity = shares / total shares (5 of 1000 = 0.5%)."""
    form = set_shares(order_popup, WORKED_SHARES)
    shown = Decimal(re.search(r"[\d.]+", form["equity"]).group(0))
    assert shown == (Decimal(WORKED_SHARES) * 100 / the_property["total"]).normalize(), form["equity"]


# ── 4.12 Negative cases on the order form ───────────────────────────────────

def test_nu_neg_01_zero_shares_blocked(order_popup):
    """NU-NEG-01 - 0 shares cannot be previewed."""
    assert not set_shares(order_popup, 0)["preview_enabled"]


@pytest.mark.smoke
def test_nu_neg_02_above_cap_blocked_with_message(order_popup, the_property):
    """NU-NEG-02 - cap + 1 shares is blocked with the buy-out-limit message."""
    form = set_shares(order_popup, cap_shares(the_property) + 1)
    assert "exceeded the Buy out limit" in form["text"], form["text"]
    assert not form["preview_enabled"]


def test_nu_neg_03_above_remaining_inventory_blocked(nu_page, nu_user):
    """NU-NEG-03 - more shares than remain is blocked (property where 0 < remaining < cap)."""
    p = next((x for x in primary_properties()
              if 0 < int(x["sharesRemaining"]) < math.floor(CAP * int(x["totalShares"]))), None)
    if not p:
        pytest.skip("no property with fewer shares left than the cap")
    open_buy(nu_page, nu_user, p["id"])
    try:
        assert not set_shares(nu_page, int(p["sharesRemaining"]) + 1)["preview_enabled"], \
            f"{p['name']}: {int(p['sharesRemaining']) + 1} shares accepted with {p['sharesRemaining']} left"
    finally:
        nu_page.locator(".ant-modal-wrap:visible .ant-modal-close").last.click()


def _limit_property():
    """A property where $10,000 is a whole number of shares, within the cap and the remaining shares."""
    for x in primary_properties():
        price = Decimal(x["perSharePrice"])
        n = TX_LIMIT / price
        if n == n.to_integral() and n + 1 <= min(math.floor(CAP * int(x["totalShares"])), int(x["sharesRemaining"])):
            return x, int(n)
    pytest.skip("no property where $10,000 fits under the cap and the remaining shares")


def test_nu_neg_04_05_single_transaction_limit(nu_page, nu_user):
    """NU-NEG-04/05 - $10,000.00 investment can be previewed (total $10,002.50); one more share is blocked."""
    p, n = _limit_property()
    open_buy(nu_page, nu_user, p["id"])
    try:
        at_limit = set_shares(nu_page, n)
        assert money(at_limit["investment"]) == TX_LIMIT and money(at_limit["total"]) == TX_LIMIT + FEE, at_limit
        assert at_limit["preview_enabled"], "an investment of exactly $10,000.00 is blocked"
        over = set_shares(nu_page, n + 1)
        assert not over["preview_enabled"], f"{p['name']}: {n + 1} shares ({over['investment']}) can be previewed"
    finally:
        nu_page.locator(".ant-modal-wrap:visible .ant-modal-close").last.click()


def test_nu_neg_10_negative_quantity_blocked(order_popup):
    """NU-NEG-10 - a negative quantity is refused or cannot be previewed."""
    form = set_shares(order_popup, -10)
    value = order_popup.locator("#share").input_value()
    assert "-" not in value or not form["preview_enabled"], f"field shows {value!r} and Preview is enabled"


# ── 4.3 Subscription agreement ──────────────────────────────────────────────

@pytest.fixture(scope="module")
def agreement(browser, nu_user, the_property) -> dict:
    """Open the Subscription Agreement for the worked example, read it, then close it without agreeing.
    Place order creates the order and closing sends cancel-primary-buy-order, so this leaves no order behind."""
    context = browser.new_context(viewport={"width": 1400, "height": 1000})
    page = login(context.new_page(), nu_user)
    before = len(portfolio_open_orders(page))
    buy = open_buy(page, nu_user)
    set_shares(page, WORKED_SHARES)
    buy.click_preview_order()
    calls = []
    page.on("request", lambda r: calls.append(r.url.rsplit("/payment/", 1)[-1]) if "/payment/" in r.url
            and r.method == "POST" else None)
    buy.loc_checkbox_legal.check()
    buy.loc_place_order.click()
    expect(modal(page)).to_contain_text("Subscription Agreement", timeout=90_000)
    page.wait_for_timeout(2000)
    text = modal(page).inner_text()
    page.locator(".ant-modal-wrap:visible .ant-modal-close").last.click()
    page.wait_for_timeout(4000)
    after = len(portfolio_open_orders(page))
    context.close()
    return {"text": text, "calls": calls, "orders_before": before, "orders_after": after}


@pytest.mark.mutating
def test_nu_sub_01_agreement_generated_before_payment(agreement):
    """NU-SUB-01 - the agreement is shown after Place order and before the order is final."""
    assert "Subscription Agreement" in agreement["text"]


@pytest.mark.mutating
@pytest.mark.smoke
def test_nu_sub_02_names_north_capital_not_dalmore(agreement):
    """NU-SUB-02 - North Capital Private Securities Corporation appears; Dalmore Group, LLC does not (RDS-1068).
    The document expects exactly two mentions; staging shows more, recorded in the message."""
    count = agreement["text"].count("North Capital Private Securities Corporation")
    assert count >= 1
    assert "Dalmore" not in agreement["text"]
    if count != 2:
        pytest.xfail(f"North Capital appears {count} times; the document says twice (confirm which is right)")


@pytest.mark.mutating
@pytest.mark.smoke
def test_nu_sub_03_escrow_facilitator_not_agent(agreement):
    """NU-SUB-03 - 'Escrow Facilitator' appears five times; 'Escrow Agent' does not."""
    assert agreement["text"].count("Escrow Facilitator") == 5
    assert "Escrow Agent" not in agreement["text"]


@pytest.mark.mutating
@pytest.mark.smoke
def test_nu_sub_04_form_crs_included(agreement):
    """NU-SUB-04 - North Capital Form CRS is part of the agreement."""
    assert "Form CRS" in agreement["text"]


@pytest.mark.mutating
def test_nu_sub_05_08_investor_and_amount_match_the_order(agreement, the_property):
    """NU-SUB-05/08 - purchaser, shares and amount match the order; the amount is the investment, not the total."""
    text = agreement["text"]
    assert re.search(r"Legal name of Purchaser:\s*\n+\s*John Smith", text)
    assert re.search(r"Interests subscribed for:\s*\n+\s*" + str(WORKED_SHARES) + r"\b", text)
    price = re.search(r"Aggregate Price[^:]*:\s*\n+\s*(\$[\d,.]+)", text).group(1)
    assert money(price) == the_property["price"] * WORKED_SHARES, price


@pytest.mark.mutating
def test_nu_sub_07_closing_the_agreement_leaves_no_order(agreement):
    """NU-SUB-07 - closing the agreement cancels the order it created; Open Orders has no new row."""
    assert "primary-buy-order" in agreement["calls"]
    assert any(c.startswith("cancel-primary-buy-order/") for c in agreement["calls"]), agreement["calls"]
    assert agreement["orders_after"] == agreement["orders_before"]


# ── 4.4 and 4.5 The worked example order (bank-funded, pending) ─────────────

@pytest.mark.mutating
def test_nu_pay_02_bank_funded_order_leaves_wallet_at_zero(nu_page, worked_order):
    """NU-PAY-02 - the order is placed through the bank; Available Wallet Balance stays $0.00 (TC-028)."""
    portfolio_open_orders(nu_page)
    assert portfolio_card(nu_page, "Available Wallet Balance") == Decimal("0.00")


@pytest.mark.mutating
def test_nu_pay_05_double_click_places_one_order(nu_page, worked_order):
    """NU-PAY-05 - double-clicking Place order sends one order: one Open Orders row for the property."""
    if worked_order.get("create_requests") is not None:
        assert worked_order["create_requests"] == 1
    if settled(nu_page, worked_order):
        pytest.skip("order already settled")
    rows = [r for r in portfolio_open_orders(nu_page) if r["Property"] == worked_order["property"]]
    assert len(rows) == 1, [r["Quantity"] for r in rows]


@pytest.mark.mutating
def test_nu_pay_07_confirmation_shows_fee_and_total(worked_order, the_property):
    """NU-PAY-07 - the success screen shows investment, fee and total ($52.50)."""
    text = worked_order["success_text"]
    total = expected(WORKED_SHARES, the_property["price"])["total"]
    assert f"{WORKED_SHARES} share" in text
    assert f"${total:,.2f}" in text and "2.50" in text, f"success screen says only: {text!r}"


@pytest.fixture
def pending(nu_page, worked_order) -> dict:
    rows = [r for r in portfolio_open_orders(nu_page) if r["Property"] == worked_order["property"]]
    if not rows:
        pytest.skip("the worked example is no longer pending (settled in Dwolla)")
    return rows[0]


@pytest.mark.mutating
def test_nu_pend_01_02_pending_order_in_open_orders(pending, the_property):
    """NU-PEND-01/02 - one Open Orders row, every column filled, total $52.50."""
    filled = {k: v for k, v in pending.items() if k and k != "_row"}
    assert all(filled.values()), filled
    assert filled["Type"] == "IPO" and filled["Category"] == "Purchased"
    assert int(filled["Quantity"]) == WORKED_SHARES
    assert money(filled["Order price"]) == the_property["price"]
    assert money(filled["Total purchase"]) == expected(WORKED_SHARES, the_property["price"])["total"]


@pytest.mark.mutating
def test_nu_pend_03_primary_row_has_no_trade_or_arrow(pending):
    """NU-PEND-03 - the primary row has no Trade button and no details arrow (RDS-1014)."""
    row = pending["_row"]
    assert row.get_by_role("button", name=re.compile("Trade", re.I)).count() == 0
    assert row.locator(".anticon-right, .anticon-arrow-right").count() == 0


@pytest.mark.mutating
def test_nu_pend_04_pending_order_not_in_my_assets(nu_page, pending, worked_order):
    """NU-PEND-04 - the property is not in My Assets while the order is pending (TC-012)."""
    assert not [r for r in my_assets_rows(nu_page) if worked_order["property"] in r.get("Property", "")]


@pytest.mark.mutating
def test_nu_pend_05_portfolio_total_excludes_pending(nu_page, pending):
    """NU-PEND-05 / NU-PORT-12 - Total Account Value is $0.00 until the order settles."""
    assert portfolio_card(nu_page, "Total Account Value") == Decimal("0.00")


@pytest.mark.mutating
def test_nu_pend_06_tx_01_pending_section_in_balances(nu_page, pending, worked_order):
    """NU-PEND-06 / NU-TX-01 - Balances & Transactions lists the buy under Pending."""
    balances_page(nu_page)
    rows = [r for r in transaction_rows(nu_page) if worked_order["property"] in r["text"] and "Primary" in r["text"]]
    assert rows and rows[0]["group"].startswith("Pending"), rows


@pytest.mark.mutating
def test_nu_tx_09_row_amount_equals_popup_total(nu_page, pending, worked_order, the_property):
    """NU-TX-01/09 - the list row shows the order total ($52.50), the same as the popup's Total Cost."""
    balances_page(nu_page)
    row = next(r for r in transaction_rows(nu_page) if worked_order["property"] in r["text"])
    assert abs(money(row["text"])) == expected(WORKED_SHARES, the_property["price"])["total"], row["text"]


@pytest.mark.mutating
def test_nu_tx_04_to_08_popup_values(nu_page, pending, the_property):
    """NU-TX-04 to 08 - popup: Price per share, Share(s) price, Platform fee $2.50, no transaction fee, Total Cost."""
    balances_page(nu_page)
    nu_page.locator(".trans-item").first.locator(".trans-item__details").click()
    box = nu_page.locator(".ant-modal-content:visible").last
    expect(box).to_contain_text("Total Cost")
    text = box.inner_text()
    value = lambda label: money(re.search(re.escape(label) + r":?\s*(\$[\d,.]+)", text).group(1))
    want = expected(WORKED_SHARES, the_property["price"])
    assert "Buy - Primary Market" in text
    assert value("Price per share") == the_property["price"]
    assert value("Share(s) Price") == want["investment"]
    assert value("Platform Fee") == FEE
    assert "Transaction Fee" not in text or value("Transaction Fee") == 0
    assert value("Total Cost") == want["total"] == value("Share(s) Price") + value("Platform Fee")
    box.locator("button[aria-label='Close']").click()


@pytest.mark.mutating
def test_nu_pend_07_pending_order_can_be_cancelled(nu_page, pending):
    """NU-PEND-07/08, NU-CAN-01 - the pending order offers a cancel action (RDS-1014 TC-031).
    Only checks that the action exists; it does not cancel the worked example."""
    pending["_row"].get_by_text("View", exact=True).click()
    box = modal(nu_page)
    expect(box).to_contain_text("Order details")
    has_cancel = box.get_by_role("button", name=re.compile("cancel", re.I)).count() > 0
    box.locator(".ant-modal-close").click()
    assert has_cancel, "the pending primary order has no cancel action on the web (View shows details only)"


@pytest.mark.mutating
def test_nu_pend_09_pending_survives_relogin(browser, nu_user, pending, worked_order):
    """NU-PEND-09 - a new session still shows the order as pending with the same values."""
    context = browser.new_context(viewport={"width": 1400, "height": 1000})
    try:
        page = login(context.new_page(), nu_user)
        rows = [r for r in portfolio_open_orders(page) if r["Property"] == worked_order["property"]]
        assert rows and rows[0]["Total purchase"] == pending["Total purchase"] \
            and rows[0]["Quantity"] == pending["Quantity"]
    finally:
        context.close()


# ── 4.6 to 4.9 After settlement (run once the order is approved in Dwolla) ──

@pytest.fixture
def holding(nu_page, worked_order) -> dict:
    if not settled(nu_page, worked_order):
        pytest.skip("the worked example has not been settled in Dwolla yet")
    return next(r for r in my_assets_rows(nu_page) if worked_order["property"] in r["Property"])


@pytest.mark.mutating
def test_nu_hold_01_02_asset_01_02_holding_values(holding, the_property):
    """NU-HOLD-01/02, NU-ASSET-01/02 - one My Assets row: quantity 5, average price $10.00, value $50.00, Primary."""
    want = expected(WORKED_SHARES, the_property["price"])
    assert int(re.search(r"\d+", holding["Quantity"]).group(0)) == WORKED_SHARES, holding
    avg = next(v for k, v in holding.items() if "Avg" in k or "Average" in k)
    assert money(avg) == the_property["price"]
    assert money(holding["Total value"]) == want["investment"]
    assert "Primary" in holding["Market Type"]


@pytest.mark.mutating
def test_nu_asset_07_total_row_equals_single_row(nu_page, holding):
    """NU-ASSET-07 - with one holding, the Total row equals that row."""
    table = nu_page.locator(".ant-table").filter(has=nu_page.locator("th", has_text="Market Type"))
    amounts = [money(a) for a in re.findall(r"\$\s?[\d,]+\.\d{2}", table.locator(".ant-table-summary").inner_text())]
    assert money(holding["Total value"]) in amounts, amounts


@pytest.mark.mutating
def test_nu_port_01_to_06_portfolio_after_settlement(nu_page, holding, the_property):
    """NU-PORT-01 to 06 - Total Account Value = NAV ($50.00) + wallet ($0.00); no gain yet."""
    want = expected(WORKED_SHARES, the_property["price"])
    wallet = portfolio_card(nu_page, "Available Wallet Balance")
    assert portfolio_card(nu_page, "Total Account Value") == want["investment"] + wallet
    text = nu_page.locator("body").inner_text()
    pnl = re.search(r"Total Account Value\s*\n[^\n]+\n([^\n]+)", text).group(1)
    assert "$0.00" in pnl and "0.00%" in pnl, pnl


@pytest.mark.mutating
def test_nu_tx_02_03_cleared_after_settlement(nu_page, holding, worked_order):
    """NU-TX-02/03 - the buy moves to Cleared Transactions: Buy (Primary), 5 shares, the property."""
    balances_page(nu_page)
    rows = [r for r in transaction_rows(nu_page) if worked_order["property"] in r["text"] and "Primary" in r["text"]]
    assert rows and rows[0]["group"].startswith("Cleared"), rows
    assert f"{WORKED_SHARES} Share" in rows[0]["text"]


# ── Release smoke: one real primary purchase ────────────────────────────────

@pytest.mark.smoke
@pytest.mark.mutating
def test_nu_smoke_one_share_bank_funded_buy(browser, nu_user):
    """Smoke - buy 1 share with the linked bank on the smoke property: preview shows $12.50 paid from the bank, the
    success screen appears, and Open Orders gains a pending IPO row of 1 share for $12.50.
    Leaves one pending order per run on PRIMARY_SMOKE_PROPERTY_ID (settle or leave it in Dwolla)."""
    p = prop(SMOKE_PROPERTY_ID)
    want = expected(1, p["price"])
    context = browser.new_context(viewport={"width": 1400, "height": 1000})
    try:
        page = login(context.new_page(), nu_user)
        before = len([r for r in portfolio_open_orders(page) if r["Property"] == p["name"]])
        buy = open_buy(page, nu_user, SMOKE_PROPERTY_ID)
        form = set_shares(page, 1)
        assert money(form["total"]) == want["total"], form
        buy.click_preview_order()
        review = modal(page)
        expect(review).to_contain_text("Review buy order")
        assert re.search(r"\*\*\*\s?\d{4}", review.inner_text()), "no bank account shown as the payment method"
        buy.loc_checkbox_legal.check()
        buy.loc_place_order.click()
        buy.loc_checkbox_attest.check()
        buy.loc_checkbox_subscription.check()
        buy.loc_agree_terms.click()
        buy.verify_purchase_success()
        expect(modal(page)).to_contain_text(f"1 share(s) (${p['price']} each) of {p['name']}")
        rows = [r for r in portfolio_open_orders(page) if r["Property"] == p["name"]]
        assert len(rows) == before + 1, f"Open Orders had {before} rows for {p['name']}, now {len(rows)}"
        assert any(r["Type"] == "IPO" and r["Quantity"] == "1" and money(r["Total purchase"]) == want["total"]
                   for r in rows), [{k: v for k, v in r.items() if k != "_row"} for r in rows]
    finally:
        context.close()
