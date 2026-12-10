"""Helpers shared by the Primary Market tests: property figures, the saved new user, the buy popup, Portfolio and
Balances & Transactions readers. Plain functions, no fixtures or tests."""
import json
import math
import os
import re
from decimal import Decimal
from pathlib import Path

import requests
from playwright.sync_api import Page, expect

from realbricks.Configs.constants import API_BASE_URL, BASE_URL
from realbricks.Page.initial_buy_flow import BuyFlow

USER_FILE = Path(__file__).parents[1] / "test_data" / "primary_nu_user.json"
PROPERTY_ID = int(os.getenv("PRIMARY_NU_PROPERTY_ID", "295"))
# The release smoke buy uses another property, so its pending orders do not mix with the worked example
SMOKE_PROPERTY_ID = int(os.getenv("PRIMARY_SMOKE_PROPERTY_ID", "302"))
FEE = Decimal("2.50")
CAP = Decimal("0.098")
WORKED_SHARES = 5
TX_LIMIT = Decimal("10000")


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
            "price": Decimal(p["perSharePrice"]).quantize(Decimal("0.01")),
            # Quick picks set per property in admin: Property Management -> Share Selection
            "suggested": int(p["suggestedShares"]), "popular": int(p["popularShares"])}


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


def owned_shares(page: Page, property_name: str) -> int:
    """The signed-in user's shares in a property, held and pending. Uses its own tab so an open popup is left alone."""
    tab = page.context.new_page()
    try:
        pending = portfolio_open_orders(tab)
        held = my_assets_rows(tab)
        return sum(int(r["Quantity"].replace(",", "")) for r in pending + held if r["Property"] == property_name)
    finally:
        tab.close()
