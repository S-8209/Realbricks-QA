"""Platform-fee race through the ADMIN UI: two browser tabs, one pending match ticked in each, both APPROVE clicks
fired at the same scheduled instant. Rule: the $2.50 platform fee is charged once per order per side."""
import logging
import os
from decimal import Decimal
import pytest
from realbricks.Configs.constants import ADMIN_EMAIL, ADMIN_PASSWORD
from realbricks.test.test_secondary_open_orders import _cancel_if_still_open
from realbricks.test.test_secondary_fee_race import _place, BIG_QTY, FILLS
from realbricks.Page.secondary_market_flow import S_open_orders
from realbricks.test_data.secondary_trade_data import TRADER_A, TRADER_B, SM_PROPERTY_NAME, SM_PROPERTY_ID, TRADE_PRICE

logger = logging.getLogger(__name__)
ADMIN_UI = os.getenv("ADMIN_UI_URL", "https://staging-backendui.realbricks.com")
PLATFORM_FEE = Decimal("2.50")


def _login(context, db):
    page = context.new_page()
    page.goto(f"{ADMIN_UI}/login")
    page.fill("input[name=email]", ADMIN_EMAIL)
    page.fill("input[name=password]", ADMIN_PASSWORD)
    since = db.now()
    page.get_by_role("button", name="SIGN IN").click()
    page.wait_for_url("**/verify-otp")
    otp = str(db.wait_for_admin_otp(since))
    for i, ch in enumerate(otp):
        page.locator("input[type=text]").nth(i).fill(ch)
    page.get_by_role("button", name="SUBMIT OTP").click()
    page.wait_for_url(lambda u: "verify-otp" not in u and "login" not in u)
    page.close()


def _prepare_tab(context, transaction_id):
    """Pending tab filtered to one match, its row ticked, APPROVE ready to click."""
    page = context.new_page()
    page.goto(f"{ADMIN_UI}/transactions#Pending")
    # Newest first, 10 per page: a match placed seconds ago is on page 1. The table fills a few seconds after load.
    row = page.locator("tbody tr").filter(has=page.get_by_text(str(transaction_id), exact=True))
    row.first.wait_for(timeout=40000)
    row.first.locator("input[type=checkbox]").check()
    return page


def _click_both_at(pages, delay_ms=1500):
    """Open the 'Are you sure?' dialog in each tab, then schedule both YES, APPROVE clicks (the click that sends the
    request) for the same wall-clock instant, inside the pages, so no Python call sits between them."""
    for p in pages:
        p.locator("button").filter(has_text="APPROVE").first.click()
        p.locator("button").filter(has_text="YES, APPROVE").wait_for(timeout=10000)
    target = pages[0].evaluate("Date.now()") + delay_ms
    for p in pages:
        p.evaluate(
            """t => { const b=[...document.querySelectorAll('button')].find(x=>/yes, approve/i.test(x.innerText));
                      setTimeout(()=>b.click(), t-Date.now()); }""", target)
    pages[0].wait_for_timeout(delay_ms + 3000)


@pytest.mark.mutating
@pytest.mark.parametrize("big_side", ["seller", "buyer"])
def test_admin_ui_parallel_approvals_charge_platform_fee_once(big_side, aged_trading_pair, trading_pair, db_client, browser):
    price = f"{TRADE_PRICE:.2f}"
    a_id, b_id = int(TRADER_A["user_id"]), int(TRADER_B["user_id"])
    pages = {a_id: trading_pair["seller"], b_id: trading_pair["buyer"]}
    for uid in pages:
        db_client.backdate_secondary_purchases(uid)
    holdings = {u: db_client.get_holding_shares(u, SM_PROPERTY_ID) for u in pages}
    seller_id = max(holdings, key=holdings.get)
    buyer_id = next(u for u in pages if u != seller_id)
    if holdings[seller_id] < BIG_QTY:
        pytest.skip(f"Neither trader holds {BIG_QTY} shares: {holdings}")
    seller_page, buyer_page = pages[seller_id], pages[buyer_id]
    big_id, big_page, big_type, big_kind = (
        (seller_id, seller_page, "Sold", "sell") if big_side == "seller" else (buyer_id, buyer_page, "Bought", "buy"))
    small_page, small_kind = (buyer_page, "buy") if big_side == "seller" else (seller_page, "sell")

    context = browser.new_context(viewport={"width": 1600, "height": 900})
    orders = S_open_orders(big_page, SM_PROPERTY_NAME)
    try:
        _place(big_page, big_kind, BIG_QTY, price)
        matches = []
        for qty in FILLS:
            started = db_client.now()
            _place(small_page, small_kind, qty, price)
            m = db_client.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
            assert m and int(m["numberOfShares"]) == qty
            matches.append(m)
        _login(context, db_client)
        tabs = [_prepare_tab(context, m["id"]) for m in matches]
        _click_both_at(tabs)
        rows = []
        for m in matches:
            assert db_client.wait_for_secondary_trade(m["matchId"]), f"match {m['id']} not approved via the UI"
            t = db_client.wait_for_transfer(m["matchId"], big_id, big_type)
            ap = db_client.fetch_one('SELECT "approvedAt" FROM public."MatchedTradeApproval" WHERE id=%s', (m["id"],))
            rows.append(dict(match=m["id"], shares=int(m["numberOfShares"]), transfer=t["id"], platform=t["platformFees"], approved_at=ap["approvedAt"]))
        gap = abs((rows[0]["approved_at"] - rows[1]["approved_at"]).total_seconds()) * 1000
        print(f"\nRESULT ui big={big_side} approval_gap={gap:.0f}ms | " +
              " | ".join(f"match {r['match']} ({r['shares']}sh) transfer {r['transfer']} platform {r['platform']}" for r in rows))
        assert [r["platform"] for r in rows].count(PLATFORM_FEE) == 1 and all(r["platform"] in (Decimal("0"), PLATFORM_FEE) for r in rows), rows
    except Exception as e:
        print(f"\nBODY-ERROR {type(e).__name__}: {str(e)[:400]}")
        raise
    finally:
        context.close()
        try:
            _cancel_if_still_open(orders, "Sell" if big_kind == "sell" else "Buy", price)
        except Exception as e:
            print(f"\nCLEANUP-ERROR (order not cancellable, probably still has a pending match): {str(e)[:120]}")
