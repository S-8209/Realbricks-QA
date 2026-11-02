import logging
import random
import pytest
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import TIMEOUT_MEDIUM, TIMEOUT_LONG, PORTFOLIO_URL
from realbricks.Page.secondary_market_flow import S_sell_flow, S_open_orders
from realbricks.test_data.secondary_trade_data import SM_PROPERTY_NAME

logger = logging.getLogger(__name__)


@pytest.fixture
def resting_sell_order(secondary_seller_user: Page):
    """Place a sell far above the book so it rests, at a price unique to this run so its row is unambiguous."""
    price = f"{random.randint(5000, 9800) / 100:.2f}"
    sell_flow = S_sell_flow(secondary_seller_user, SM_PROPERTY_NAME)
    sell_flow.create_sell_order("custom", "custom", "1", price)
    expect(sell_flow.place_order_button).to_be_hidden(timeout=TIMEOUT_LONG)
    secondary_seller_user.goto(PORTFOLIO_URL)
    orders = S_open_orders(secondary_seller_user, SM_PROPERTY_NAME)
    expect(orders.order_rows("Sell", price).first).to_be_visible(timeout=TIMEOUT_MEDIUM)
    return orders, price


@pytest.mark.mutating
class TestCancelOpenOrder:
    def test_cancel_open_sell_order(self, resting_sell_order):
        orders, price = resting_sell_order
        orders.cancel_order("Sell", price)
        orders.page.goto(PORTFOLIO_URL)
        expect(orders.order_rows("Sell", price)).to_have_count(0, timeout=TIMEOUT_MEDIUM)

    def test_cancel_dialog_back_keeps_order(self, resting_sell_order):
        orders, price = resting_sell_order
        try:
            orders.open_order_details("Sell", price)
            orders.click_cancel_order()
            expect(orders.cancel_dialog).to_be_visible()
            orders.safe_click(orders.back_button, "Click Back on cancel dialog")
            expect(orders.cancel_dialog).to_be_hidden()
            orders.page.goto(PORTFOLIO_URL)
            expect(orders.order_rows("Sell", price).first).to_be_visible(timeout=TIMEOUT_MEDIUM)
        finally:
            orders.page.goto(PORTFOLIO_URL)
            orders.cancel_order("Sell", price)
