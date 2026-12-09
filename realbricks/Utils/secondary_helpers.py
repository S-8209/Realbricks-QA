"""Steps shared by the Secondary Market order, fee-race and admin tests. Plain functions, no fixtures or tests."""
import logging
import os
import threading

import requests
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from realbricks.Configs.constants import ADMIN_API_BASE_URL, ADMIN_EMAIL, ADMIN_PASSWORD, PORTFOLIO_URL, TIMEOUT_MEDIUM
from realbricks.Page.secondary_market_flow import S_open_orders, S_portfolio_buy_flow, S_sell_flow
from realbricks.test_data.secondary_trade_data import SM_PROPERTY_NAME

logger = logging.getLogger(__name__)

ADMIN_UI = os.getenv("ADMIN_UI_URL", "https://staging-backendui.realbricks.com")
BIG_QTY, FILLS = 16, (2, 14)   # same 1:7 shape as 40 = 5 + 35, with fewer shares


def admin_ui_login(context, db):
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


def cancel_if_still_open(orders: S_open_orders, side: str, price: str) -> None:
    """Teardown: a failed test must not leave its order resting on shared staging (at its original or edited price)."""
    orders.cleanup_prices.add((side, price))
    for order_side, order_price in sorted(orders.cleanup_prices):
        orders.page.goto(PORTFOLIO_URL)
        try:
            # The table renders after the page settles, so a bare count() can read 0 for an order that is there
            orders.order_rows(order_side, order_price).first.wait_for(timeout=TIMEOUT_MEDIUM)
        except PlaywrightTimeoutError:
            continue  # not on the book: the test already cancelled it
        orders.cancel_order(order_side, order_price)


def place_order(page, side, qty, price):
    if side == "sell":
        S_sell_flow(page, SM_PROPERTY_NAME).create_sell_order("custom", "custom", str(qty), price)
    else:
        S_portfolio_buy_flow(page, SM_PROPERTY_NAME).create_buy_order("custom", "custom", str(qty), price)
    done = page.locator(".ant-modal.success").get_by_role("button", name="Done")
    try:
        done.wait_for(state="visible", timeout=15000)
    except PlaywrightTimeoutError:
        # Seen once: the Place order click did not register and the confirmation stayed open. Click it again.
        place = page.get_by_role("button", name="Place order")
        assert place.is_visible(), "Order neither confirmed nor waiting on the Place order button"
        place.click()
    S_open_orders(page, SM_PROPERTY_NAME).dismiss_result_modal()


def approve_in_parallel(admin_api, match_ids):
    """One approve request per match, released together. Plain requests + threads: Playwright's request context
    must stay on its own thread."""
    gate = threading.Barrier(len(match_ids))
    results = {}

    def approve(match_id):
        gate.wait()
        r = requests.post(
            f"{ADMIN_API_BASE_URL}/api/v1/transactions/secondary-trade/bulk-approve",
            json={"selectedTradeId": [str(match_id)]},
            headers={"Authorization": f"Bearer {admin_api.token}"},
            timeout=60,
        )
        results[match_id] = (r.status_code, r.text[:120])

    threads = [threading.Thread(target=approve, args=(m,)) for m in match_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(code < 300 for code, _ in results.values()), f"Parallel approval failed: {results}"
    logger.info(f"Approved in parallel: {results}")
