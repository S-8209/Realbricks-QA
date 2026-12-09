import logging
import pytest
from realbricks.Page.balance_transaction import balance_and_transaction
from realbricks.Utils.utils import clean_value, values_match
from realbricks.Configs.constants import (
    TRANSACTION_TYPE_SECONDARY_BUY,
    TRANSACTION_TYPE_SECONDARY_SELL,
    SHARE_TYPE_FILTER_SECONDARY,
)

pytestmark = pytest.mark.smoke

logger = logging.getLogger(__name__)

PLATFORM_FEE = 2.5
TRANSACTION_FEE_RATE = 0.01
MAX_ROWS = 10  # newest rows only; each one is a popup round-trip


def _secondary_history(page, transaction_type):
    history = balance_and_transaction(page)
    history.navigation()
    history.apply_share_type_filter(SHARE_TYPE_FILTER_SECONDARY)
    history.apply_transaction_type_filter(transaction_type)
    return history


def _each_row(history):
    """Yield (list_amount, popup) for the newest rows, closing each popup before the next."""
    total = history.get_transactions_count()
    if total == 0:
        pytest.skip("No transactions of this type for the account yet")
    for index in range(min(total, MAX_ROWS)):
        list_amount = clean_value(history.get_row_amount(index))
        popup = history.get_detailed_transaction_pop_up_detail(index)
        history.close_transaction_popup()
        yield list_amount, popup


class TestSecondaryTransactionHistory:
    """Balances & Transactions after real secondary trades. Read-only: uses whatever trades the accounts have."""

    def test_sell_history_fee_breakdown(self, trading_pair):
        """Every sell payout: 1% transaction fee on the shares filled; platform fee only on the first fill of an order."""
        history = _secondary_history(trading_pair["seller"], TRANSACTION_TYPE_SECONDARY_SELL)
        for list_amount, p in _each_row(history):
            share_amount = clean_value(p["total_share_amount"])
            transaction_fee = clean_value(p["transaction_fee"])
            platform_fee = clean_value(p["platform_fee"])
            order = p["order_number"]

            assert values_match(transaction_fee, share_amount * TRANSACTION_FEE_RATE), \
                f"{order}: transaction fee {transaction_fee} is not 1% of {share_amount}"
            # $0 is the follow-up fill of a partially filled order, which already paid it on its first fill
            assert platform_fee in (PLATFORM_FEE, 0), f"{order}: unexpected platform fee {platform_fee}"
            expected_proceeds = share_amount - transaction_fee - platform_fee
            assert values_match(clean_value(p["total_cost"]), expected_proceeds), \
                f"{order}: proceeds {p['total_cost']} != {expected_proceeds}"
            assert values_match(list_amount, expected_proceeds), \
                f"{order}: list shows {list_amount} but the popup works out to {expected_proceeds}"

    def test_buy_history_fee_breakdown(self, trading_pair):
        """Every buy: 1% transaction fee and the platform fee added on top; the $2.50 is charged once per order, so a
        follow-up fill of the same order shows $0.00 (RDS-1044; the once-per-order check is in test_secondary_fees.py)."""
        history = _secondary_history(trading_pair["buyer"], TRANSACTION_TYPE_SECONDARY_BUY)
        for list_amount, p in _each_row(history):
            share_amount = clean_value(p["total_share_amount"])
            transaction_fee = clean_value(p["transaction_fee"])
            platform_fee = clean_value(p["platform_fee"])
            order = p["order_number"]

            assert values_match(transaction_fee, share_amount * TRANSACTION_FEE_RATE), \
                f"{order}: transaction fee {transaction_fee} is not 1% of {share_amount}"
            assert platform_fee in (PLATFORM_FEE, 0), f"{order}: unexpected platform fee {platform_fee}"
            expected_cost = share_amount + transaction_fee + platform_fee
            assert values_match(clean_value(p["total_cost"]), expected_cost), \
                f"{order}: total cost {p['total_cost']} != {expected_cost}"
            # The list shows money leaving the account as a negative amount
            assert values_match(list_amount, -expected_cost), \
                f"{order}: list shows {list_amount} but the popup works out to -{expected_cost}"
