import logging
import re
import pytest
from playwright.sync_api import Page, expect
from realbricks.Page.secondary_market_flow import S_buy_flow, S_sell_flow
from realbricks.test_data.secondary_trade_data import (
    SM_PROPERTY_NAME, TRADE_PRICE,
    MIN_ORDER_AMOUNT_MESSAGE, MAX_ORDER_AMOUNT_MESSAGE,
    BUY_ZERO_SHARES_MESSAGE, SELL_ZERO_SHARES_MESSAGE,
    BUY_MIN_PRICE_MESSAGE, SELL_MIN_PRICE_MESSAGE, BUY_MAX_PRICE_MESSAGE, MIN_SHARE_PRICE_MESSAGE,
)

pytestmark = pytest.mark.smoke

logger = logging.getLogger(__name__)

PRICE = f"{TRADE_PRICE:.2f}"


@pytest.fixture
def buy_form(secondary_non_mutating_user: Page) -> S_buy_flow:
    flow = S_buy_flow(secondary_non_mutating_user, SM_PROPERTY_NAME)
    flow.open_buy_form()
    return flow


@pytest.fixture
def sell_form(secondary_non_mutating_user: Page) -> S_sell_flow:
    flow = S_sell_flow(secondary_non_mutating_user, SM_PROPERTY_NAME)
    flow.open_sell_form()
    return flow


def _price_of(label: str) -> str:
    """'Best ask: $10.01' -> '10.01'"""
    return re.search(r"\$([\d,]+\.\d{2})", label).group(1).replace(",", "")


def _skip_if_empty_book(price: str, side: str) -> None:
    """Best ask/bid read $0.00 when the book is empty and the shortcut fills nothing."""
    if float(price) == 0:
        pytest.skip(f"No open {side} on the order book; shortcut has nothing to fill")


def _to_have_price(locator, expected: str) -> None:
    """The field drops trailing zeros ('10.1' for a '$10.10' label), so match on the number, not the text."""
    stripped = expected.rstrip("0").rstrip(".")
    expect(locator).to_have_value(re.compile(rf"^{re.escape(stripped)}0*$"))


# ── Quantity ──────────────────────────────────────────────────────────────────
class TestQuantityValidation:
    def test_buy_zero_shares_rejected(self, buy_form):
        buy_form.enter_price("custom", PRICE)
        buy_form.enter_share_quantity("custom", "0")
        expect(buy_form.form_error.filter(has_text=BUY_ZERO_SHARES_MESSAGE)).to_be_visible()
        expect(buy_form.preview_order).to_be_disabled()

    def test_sell_zero_shares_rejected(self, sell_form):
        sell_form.enter_price("custom", PRICE)
        sell_form.enter_share_quantity("custom", "0")
        expect(sell_form.form_error.filter(has_text=SELL_ZERO_SHARES_MESSAGE)).to_be_visible()
        expect(sell_form.preview_order).to_be_disabled()

    def test_buy_empty_quantity_blocks_preview(self, buy_form):
        buy_form.enter_price("custom", PRICE)
        buy_form.enter_share_quantity("custom", "")
        expect(buy_form.preview_order).to_be_disabled()

    def test_sell_empty_quantity_blocks_preview(self, sell_form):
        sell_form.enter_price("custom", PRICE)
        sell_form.enter_share_quantity("custom", "")
        expect(sell_form.preview_order).to_be_disabled()

    @pytest.mark.parametrize("typed", ["-1", "1.5"])
    def test_buy_quantity_only_accepts_whole_numbers(self, buy_form, typed):
        """The field must never hold a sign or decimal point, whatever is typed."""
        buy_form.enter_share_quantity("custom", typed)
        expect(buy_form.custom_share_amount).to_have_value(re.compile(r"^\d+$"))

    @pytest.mark.parametrize("typed", ["-1", "1.5"])
    def test_sell_quantity_only_accepts_whole_numbers(self, sell_form, typed):
        sell_form.enter_share_quantity("custom", typed)
        expect(sell_form.custom_share_amount).to_have_value(re.compile(r"^\d+$"))


# ── Price ─────────────────────────────────────────────────────────────────────
class TestPriceValidation:
    def test_buy_zero_price_rejected(self, buy_form):
        buy_form.enter_share_quantity("custom", "1")
        buy_form.enter_price("custom", "0")
        expect(buy_form.form_error.filter(has_text=BUY_MIN_PRICE_MESSAGE)).to_be_visible()
        expect(buy_form.preview_order).to_be_disabled()

    def test_sell_zero_price_rejected(self, sell_form):
        sell_form.enter_share_quantity("custom", "1")
        sell_form.enter_price("custom", "0")
        expect(sell_form.form_error.filter(has_text=SELL_MIN_PRICE_MESSAGE)).to_be_visible()
        expect(sell_form.preview_order).to_be_disabled()

    def test_buy_price_above_maximum_rejected(self, buy_form):
        buy_form.enter_share_quantity("custom", "1")
        buy_form.enter_price("custom", "99999999")
        expect(buy_form.form_error.filter(has_text=BUY_MAX_PRICE_MESSAGE)).to_be_visible()
        expect(buy_form.preview_order).to_be_disabled()

    def test_buy_empty_price_blocks_preview(self, buy_form):
        buy_form.enter_share_quantity("custom", "1")
        buy_form.enter_price("custom", "")
        expect(buy_form.preview_order).to_be_disabled()

    def test_sell_empty_price_blocks_preview(self, sell_form):
        sell_form.enter_share_quantity("custom", "1")
        sell_form.enter_price("custom", "")
        expect(sell_form.preview_order).to_be_disabled()


# What the price field keeps when each string is typed: no sign, 2 decimals max, no letters
PRICE_INPUT_CASES = [("-5", "5"), ("-10.50", "10.50"), ("10.123", "10.12"), ("abc", "")]


class TestPriceInputSanitising:
    @pytest.mark.parametrize("typed, kept", PRICE_INPUT_CASES)
    def test_buy_price_field_sanitises_input(self, buy_form, typed, kept):
        buy_form.share_price.press_sequentially(typed)
        expect(buy_form.share_price).to_have_value(kept)

    @pytest.mark.parametrize("typed, kept", PRICE_INPUT_CASES)
    def test_sell_price_field_sanitises_input(self, sell_form, typed, kept):
        sell_form.custom_ask_price.press_sequentially(typed)
        expect(sell_form.custom_ask_price).to_have_value(kept)

    def test_buy_price_below_minimum_share_price_rejected(self, buy_form):
        buy_form.enter_share_quantity("custom", "5")
        buy_form.share_price.press_sequentially("5")
        expect(buy_form.form_error.filter(has_text=MIN_SHARE_PRICE_MESSAGE)).to_be_visible()

    @pytest.mark.xfail(reason="App bug: min-share-price error is shown but Preview stays enabled", strict=True)
    def test_buy_price_below_minimum_share_price_blocks_preview(self, buy_form):
        buy_form.enter_share_quantity("custom", "5")
        buy_form.share_price.press_sequentially("5")
        expect(buy_form.form_error.filter(has_text=MIN_SHARE_PRICE_MESSAGE)).to_be_visible()
        expect(buy_form.preview_order).to_be_disabled(timeout=3000)

    def test_sell_price_below_minimum_share_price_rejected(self, sell_form):
        sell_form.enter_share_quantity("custom", "5")
        sell_form.custom_ask_price.press_sequentially("5")
        expect(sell_form.form_error.filter(has_text=MIN_SHARE_PRICE_MESSAGE)).to_be_visible()

    @pytest.mark.xfail(reason="App bug: min-share-price error is shown but Preview stays enabled", strict=True)
    def test_sell_price_below_minimum_share_price_blocks_preview(self, sell_form):
        sell_form.enter_share_quantity("custom", "5")
        sell_form.custom_ask_price.press_sequentially("5")
        expect(sell_form.form_error.filter(has_text=MIN_SHARE_PRICE_MESSAGE)).to_be_visible()
        expect(sell_form.preview_order).to_be_disabled(timeout=3000)


# ── Order amount limits ($10 – $10,000) ───────────────────────────────────────
class TestOrderAmountLimits:
    def test_buy_below_minimum_amount_rejected(self, buy_form):
        buy_form.enter_share_quantity("custom", "1")
        buy_form.enter_price("custom", "5.00")
        expect(buy_form.form_error.filter(has_text=MIN_ORDER_AMOUNT_MESSAGE)).to_be_visible()
        expect(buy_form.preview_order).to_be_disabled()

    def test_sell_below_minimum_amount_rejected(self, sell_form):
        sell_form.enter_share_quantity("custom", "1")
        sell_form.enter_price("custom", "5.00")
        expect(sell_form.form_error.filter(has_text=MIN_ORDER_AMOUNT_MESSAGE)).to_be_visible()
        expect(sell_form.preview_order).to_be_disabled()

    def test_buy_above_maximum_amount_rejected(self, buy_form):
        buy_form.enter_share_quantity("custom", "2")
        buy_form.enter_price("custom", "9999.00")
        expect(buy_form.form_error.filter(has_text=MAX_ORDER_AMOUNT_MESSAGE)).to_be_visible()
        expect(buy_form.preview_order).to_be_disabled()

    def test_sell_above_maximum_amount_rejected(self, sell_form):
        sell_form.enter_share_quantity("custom", "2")
        sell_form.enter_price("custom", "9999.00")
        expect(sell_form.form_error.filter(has_text=MAX_ORDER_AMOUNT_MESSAGE)).to_be_visible()
        expect(sell_form.preview_order).to_be_disabled()


# ── Shortcut buttons ──────────────────────────────────────────────────────────
class TestPriceShortcuts:
    def test_buy_best_ask_fills_price(self, buy_form):
        expected = _price_of(buy_form.best_ask.inner_text())
        _skip_if_empty_book(expected, "asks")
        buy_form.enter_price("best_ask")
        _to_have_price(buy_form.share_price, expected)

    def test_buy_last_price_fills_price(self, buy_form):
        expected = _price_of(buy_form.last_price.inner_text())
        buy_form.enter_price("last_traded_price")
        _to_have_price(buy_form.share_price, expected)

    def test_sell_best_bid_fills_price(self, sell_form):
        expected = _price_of(sell_form.best_bid_button.inner_text())
        _skip_if_empty_book(expected, "bids")
        sell_form.enter_price("best_bid")
        _to_have_price(sell_form.custom_ask_price, expected)

    def test_sell_last_price_fills_price(self, sell_form):
        expected = _price_of(sell_form.last_price_button.inner_text())
        sell_form.enter_price("last_traded_price")
        _to_have_price(sell_form.custom_ask_price, expected)

    def test_sell_all_matches_holding_label(self, sell_form):
        label = int(re.search(r"All:\s*(\d+)", sell_form.all_share_button.inner_text()).group(1))
        assert int(float(sell_form.click_all_shares())) == label

    def test_buy_max_is_positive_whole_number(self, buy_form):
        assert int(float(buy_form.click_max_shares())) > 0
