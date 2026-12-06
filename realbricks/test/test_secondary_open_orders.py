import logging
import random
import re
import pytest
from playwright.sync_api import Page, expect, TimeoutError as PlaywrightTimeoutError
from realbricks.Configs.constants import TIMEOUT_MEDIUM, TIMEOUT_LONG, PORTFOLIO_URL
from realbricks.Page.secondary_market_flow import S_sell_flow, S_portfolio_buy_flow, S_open_orders
from realbricks.test_data.secondary_trade_data import SM_PROPERTY_NAME

logger = logging.getLogger(__name__)

PLATFORM_FEE = 2.50


def _cancel_if_still_open(orders: S_open_orders, side: str, price: str) -> None:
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
    yield orders, price
    _cancel_if_still_open(orders, "Sell", price)


@pytest.fixture
def resting_buy_order(trading_pair):
    """Place a bid at the $10.00 floor, below every resting ask, so it rests; cents are random so the row is unique."""
    page = trading_pair["buyer"]
    price = f"10.{random.randint(0, 9):02d}"
    buy_flow = S_portfolio_buy_flow(page, SM_PROPERTY_NAME)
    buy_flow.create_buy_order("custom", "custom", "1", price)
    expect(buy_flow.place_order_button).to_be_hidden(timeout=TIMEOUT_LONG)
    page.goto(PORTFOLIO_URL)
    orders = S_open_orders(page, SM_PROPERTY_NAME)
    expect(orders.order_rows("Buy", price).first).to_be_visible(timeout=TIMEOUT_MEDIUM)
    yield orders, price
    _cancel_if_still_open(orders, "Buy", price)


@pytest.mark.mutating
class TestCancelOpenOrder:
    @pytest.mark.smoke
    def test_cancel_open_buy_order(self, resting_buy_order):
        orders, price = resting_buy_order
        orders.open_order_details("Buy", price)
        orders.click_cancel_order()
        orders.confirm_cancel()
        expect(orders.result_modal).to_contain_text("successfully cancelled your order of 1 shares", timeout=TIMEOUT_MEDIUM)
        expect(orders.result_modal).to_contain_text(f"${price} each")
        orders.dismiss_result_modal()
        orders.page.goto(PORTFOLIO_URL)
        expect(orders.order_rows("Buy", price)).to_have_count(0, timeout=TIMEOUT_MEDIUM)

    @pytest.mark.smoke
    def test_cancel_open_sell_order(self, resting_sell_order):
        orders, price = resting_sell_order
        orders.cancel_order("Sell", price)
        orders.page.goto(PORTFOLIO_URL)
        expect(orders.order_rows("Sell", price)).to_have_count(0, timeout=TIMEOUT_MEDIUM)

    def test_cancel_dialog_back_keeps_order(self, resting_sell_order):
        orders, price = resting_sell_order
        orders.open_order_details("Sell", price)
        orders.click_cancel_order()
        expect(orders.cancel_dialog).to_be_visible()
        orders.safe_click(orders.back_button, "Click Back on cancel dialog")
        expect(orders.cancel_dialog).to_be_hidden()
        orders.page.goto(PORTFOLIO_URL)
        expect(orders.order_rows("Sell", price).first).to_be_visible(timeout=TIMEOUT_MEDIUM)


@pytest.mark.mutating
class TestOrderDetailsFees:
    def test_sell_order_details_fee_breakdown(self, resting_sell_order):
        orders, price = resting_sell_order
        orders.open_order_details("Sell", price)
        # Net credit renders as $0.00 first and fills in once the fees are calculated
        expect(orders.order_details).to_contain_text(
            re.compile(r"Estimated Net Credit\s*\$\s*(?!0\.00)\d"), timeout=TIMEOUT_MEDIUM
        )
        d = orders.read_order_details()
        credit = float(price)  # 1 share
        assert d["Estimated Credit"] == pytest.approx(credit)
        # Flat $2.50 per order (deducted from a sell's proceeds; added to a buy's total)
        assert d["Platform Fee"] == pytest.approx(PLATFORM_FEE)
        assert d["Broker-Dealer/ATS Fee (1%)"] == pytest.approx(credit * 0.01, abs=0.01)
        assert d["Estimated Net Credit"] == pytest.approx(
            d["Estimated Credit"] - d["Platform Fee"] - d["Broker-Dealer/ATS Fee (1%)"], abs=0.01
        )

    def test_buy_order_details_fee_breakdown(self, resting_buy_order):
        orders, price = resting_buy_order
        orders.open_order_details("Buy", price)
        # The total shows "$ NaN" until the fees are calculated
        expect(orders.order_details).to_contain_text(
            re.compile(r"Total purchase \(USD\)\s*\$\s*\d"), timeout=TIMEOUT_MEDIUM
        )
        d = orders.read_buy_order_details()
        investment = float(price)  # 1 share
        assert d["Total Investment (USD)"] == pytest.approx(investment)
        assert d["Platform Fee"] == pytest.approx(PLATFORM_FEE)
        assert d["Broker-Dealer/ATS Fee (1%)"] == pytest.approx(investment * 0.01, abs=0.01)
        assert d["Total purchase (USD)"] == pytest.approx(
            d["Total Investment (USD)"] + d["Platform Fee"] + d["Broker-Dealer/ATS Fee (1%)"], abs=0.01
        )


@pytest.mark.mutating
class TestEditOpenOrder:
    @pytest.mark.smoke
    def test_edit_form_recalculates_fees_live(self, resting_sell_order):
        """Changing the price in the edit form updates credit, ATS fee and net before anything is submitted."""
        orders, price = resting_sell_order
        new_price = "61.11"
        orders.open_edit_form("Sell", price)
        orders.safe_fill(orders.edit_limit_price, new_price, "Enter new limit price")
        expect(orders.edit_modal).to_contain_text(f"Estimated Credit${new_price}", timeout=TIMEOUT_MEDIUM)
        f = orders.read_edit_form_figures()
        assert f["Estimated Credit"] == pytest.approx(float(new_price))
        assert f["Platform fee"] == pytest.approx(PLATFORM_FEE)
        assert f["Broker-Dealer/ATS Fee (1%)"] == pytest.approx(float(new_price) * 0.01, abs=0.01)
        assert f["Estimated Net Credit"] == pytest.approx(
            f["Estimated Credit"] - f["Platform fee"] - f["Broker-Dealer/ATS Fee (1%)"], abs=0.01
        )

    @pytest.mark.smoke
    def test_edit_sell_order_price(self, resting_sell_order):
        orders, price = resting_sell_order
        new_price = f"{float(price) + 1:.2f}"
        orders.edit_order("Sell", price, new_price=new_price)
        orders.page.goto(PORTFOLIO_URL)
        expect(orders.order_rows("Sell", new_price).first).to_be_visible(timeout=TIMEOUT_LONG)
        expect(orders.order_rows("Sell", price)).to_have_count(0, timeout=TIMEOUT_MEDIUM)

    @pytest.mark.smoke
    def test_edit_buy_order_price(self, resting_buy_order):
        orders, price = resting_buy_order
        # Stay inside the $10.00-$10.09 band the fixture uses, below every resting ask, so the edited bid can't match
        cents = (int(price.split(".")[1]) + 5) % 10
        new_price = f"10.{cents:02d}"
        orders.edit_order("Buy", price, new_price=new_price)
        orders.page.goto(PORTFOLIO_URL)
        expect(orders.order_rows("Buy", new_price).first).to_be_visible(timeout=TIMEOUT_LONG)
        expect(orders.order_rows("Buy", price)).to_have_count(0, timeout=TIMEOUT_MEDIUM)

    @pytest.mark.smoke
    def test_edit_sell_order_quantity(self, resting_sell_order):
        orders, price = resting_sell_order
        orders.edit_order("Sell", price, new_quantity="2")
        orders.page.goto(PORTFOLIO_URL)
        row = orders.order_rows("Sell", price).first
        expect(row).to_be_visible(timeout=TIMEOUT_LONG)
        # Columns: property, category, date, side, price, quantity, ...
        expect(row.locator(".ant-table-cell").nth(5)).to_have_text("2", timeout=TIMEOUT_MEDIUM)

        orders.open_order_details("Sell", price)
        expect(orders.order_details).to_contain_text(
            re.compile(r"Estimated Net Credit\s*\$\s*(?!0\.00)\d"), timeout=TIMEOUT_MEDIUM
        )
        d = orders.read_order_details()
        assert d["Estimated Credit"] == pytest.approx(2 * float(price), abs=0.01)
        assert d["Broker-Dealer/ATS Fee (1%)"] == pytest.approx(2 * float(price) * 0.01, abs=0.01)
        assert d["Platform Fee"] == pytest.approx(PLATFORM_FEE)  # flat per order, not per share
