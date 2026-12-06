import pytest
from realbricks.mobile.screens.buy_screen import BuyScreen
from realbricks.test_data.buy_flow_data import calculation_data

pytestmark = [pytest.mark.mobile, pytest.mark.regression]


def _start(driver):
    return BuyScreen(driver).start_buy()


@pytest.mark.mutating
def test_buy_custom_amount_wallet(logged_in_driver):
    """TC01 - buy 1 share with wallet."""
    buy = _start(logged_in_driver).enter_shares(1).preview().pay_with_wallet().accept_legal_and_place()
    assert buy.purchase_succeeded()


@pytest.mark.mutating
def test_buy_custom_amount_bank(logged_in_driver):
    """TC02 - buy 1 share with bank."""
    buy = _start(logged_in_driver).enter_shares(1).preview().pay_with_bank().accept_legal_and_place()
    assert buy.purchase_succeeded()


@pytest.mark.parametrize("share_type,amount", calculation_data)
def test_place_order_calculations(logged_in_driver, share_type, amount):
    """TC03 - total investment / purchase on the place-order screen."""
    buy = _start(logged_in_driver).enter_shares(amount)
    investment, purchase = buy.place_order_values()
    exp_inv, exp_purchase = BuyScreen.expected(amount)
    assert investment == pytest.approx(exp_inv)
    assert purchase == pytest.approx(exp_purchase)


@pytest.mark.parametrize("share_type,amount", calculation_data)
def test_preview_order_calculations(logged_in_driver, share_type, amount):
    """TC04 - every value on the preview screen."""
    buy = _start(logged_in_driver).enter_shares(amount).preview()
    v = buy.preview_values()
    exp_inv, exp_purchase = BuyScreen.expected(amount)
    assert v["shares"] == amount
    assert v["investment"] == pytest.approx(exp_inv)
    assert v["fee"] == pytest.approx(BuyScreen.expected(0)[1])
    assert v["total"] == pytest.approx(exp_purchase)


def test_no_input_for_buy(logged_in_driver):
    """TC05 - preview disabled with no share amount."""
    buy = _start(logged_in_driver).clear_shares()
    assert not buy.preview_enabled()


def test_buy_more_than_max(logged_in_driver):
    """TC06 - preview disabled when shares exceed max."""
    buy = _start(logged_in_driver).select_max()
    buy.enter_shares(buy.shares_value() + 1)
    assert not buy.preview_enabled()


def test_buy_zero_shares(logged_in_driver):
    """TC07 - preview disabled for 0 shares."""
    buy = _start(logged_in_driver).enter_shares(0)
    assert not buy.preview_enabled()


@pytest.mark.mutating
def test_buy_max_amount_wallet(logged_in_driver):
    """TC08 - buy max with wallet (last: disables the buy button afterwards)."""
    buy = _start(logged_in_driver).select_max().preview().pay_with_wallet().accept_legal_and_place()
    assert buy.purchase_succeeded()
