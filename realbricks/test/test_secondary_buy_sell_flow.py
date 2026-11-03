import logging
import re
from playwright.sync_api import Page, expect
from decimal import Decimal, ROUND_HALF_UP
from realbricks.Page.secondary_market_flow import S_buy_flow, S_sell_flow, S_portfolio_buy_flow, S_open_orders

from datetime import datetime, timedelta, timezone
import pytest
from realbricks.Configs.constants import TIMEOUT_MEDIUM, TIMEOUT_LONG, PORTFOLIO_URL
from playwright.sync_api import expect
from realbricks.test_data.secondary_trade_data import (
    TRADER_A, TRADER_B, SM_PROPERTY_NAME, SM_PROPERTY_ID, TRADE_QTY, TRADE_PRICE,
    BUY_OWNERSHIP_EXCEEDED_MESSAGE, SELL_OWNERSHIP_EXCEEDED_MESSAGE,
)

logger = logging.getLogger(__name__)


class TestBuyClass:
    @pytest.mark.mutating
    def test_s_buy_flow_custom_amount(self, logged_in_page: Page):
        """Smoke test: place a Secondary Market buy order with custom quantity and custom price."""
        share_selection, price_selection = "custom", "custom"
        share_quantity, price_value = "5", "10.00"

        logger.info(
            f"Starting buy flow | Share Type: {share_selection}, Price Type: {price_selection}, "
            f"Share Value: {share_quantity}, Amount Value: {price_value}"
        )
        try:
            buy_flow = S_buy_flow(logged_in_page, SM_PROPERTY_NAME)
            buy_flow.create_buy_order(share_selection, price_selection, share_quantity, price_value)
            logger.info("Buy order created successfully.")

            # The app writes the heading with a curly apostrophe, so match either form
            expect(logged_in_page.get_by_text(re.compile(r"You.ve made a buy order\."))).to_be_visible()
            expect(logged_in_page.get_by_text(
                f"You have successfully requested to buy {share_quantity} shares"
            )).to_contain_text(SM_PROPERTY_NAME)

        except Exception as e:
            logger.error(
                f"Buy flow failed for Share Type: {share_selection}, Price Type: {price_selection}. Error: {str(e)}"
            )
            raise

    @pytest.mark.mutating
    def test_sell_flow_custom_amount(self, secondary_seller_user: Page):
        """Smoke test: place a Secondary Market sell order with custom quantity and custom price."""
        share_selection, price_selection = "custom", "custom"
        # Ask far above the book so it rests and can't match this account's own resting bids
        share_quantity, price_value = "5", "99.00"

        logger.info(
            f"Starting sell flow | Share Selection: {share_selection}, Price Selection: {price_selection}, "
            f"Share Quantity: {share_quantity}, Price Value: {price_value}"
        )
        try:
            sell_flow = S_sell_flow(secondary_seller_user, SM_PROPERTY_NAME)
            sell_flow.create_sell_order(share_selection, price_selection, share_quantity, price_value)
            logger.info("Sell order created successfully.")

            # Placing a sell order is slow to confirm, so check the result where it lands: Open Orders
            expect(sell_flow.place_order_button).to_be_hidden(timeout=TIMEOUT_LONG)
            secondary_seller_user.goto(PORTFOLIO_URL)
            expect(
                secondary_seller_user.locator(".ant-table-row")
                .filter(has_text=SM_PROPERTY_NAME).filter(has_text="Sell").filter(has_text=f"${price_value}")
                .first
            ).to_be_visible(timeout=TIMEOUT_MEDIUM)

        except Exception as e:
            logger.error(
                f"Sell flow failed for Share Selection: {share_selection}, Price Selection: {price_selection}. "
                f"Error: {str(e)}"
            )
            raise
        


    @pytest.mark.mutating
    def test_trading_pair_setup_works(self, aged_trading_pair, trading_pair, db_client):
        """Setup check only: purchases are aged and both traders are logged in."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=60)

        for user in (TRADER_A, TRADER_B):
            rows = db_client.fetch_all(
                'SELECT "createdAt" FROM public."PrimaryBuyOrder" '
                'WHERE "userId" = %s AND "deletedAt" IS NULL;',
                (user["user_id"],),
            )
            assert rows, f"No live Primary orders for {user['email']}"
            assert all(r["createdAt"] < cutoff for r in rows), f"{user['email']} still has a recent order"

        for role, page in trading_pair.items():
            expect(page.get_by_text("Hi,").first).to_be_visible()     
            
    @pytest.mark.mutating
    def test_secondary_matched_trade(self, admin_api, aged_trading_pair, trading_pair, db_client):
        """Seller asks, buyer bids at the same price, admin approves the match, holdings move on both sides."""
        seller_id, buyer_id = TRADER_A["user_id"], TRADER_B["user_id"]
        price = f"{TRADE_PRICE:.2f}"
        seller_before = db_client.get_holding_shares(seller_id, SM_PROPERTY_ID)
        buyer_before = db_client.get_holding_shares(buyer_id, SM_PROPERTY_ID)
        assert seller_before >= TRADE_QTY, f"Seller holds only {seller_before} shares of {SM_PROPERTY_NAME}"
        started = db_client.now()
        logger.info(f"Holdings before | seller={seller_before}, buyer={buyer_before}")

        # Seller first, so the ask is resting on the book when the bid arrives
        S_sell_flow(trading_pair["seller"], SM_PROPERTY_NAME).create_sell_order(
            "custom", "custom", str(TRADE_QTY), price
        )
        logger.info(f"Sell order placed: {TRADE_QTY} @ ${price}")
        S_portfolio_buy_flow(trading_pair["buyer"], SM_PROPERTY_NAME).create_buy_order(
            "custom", "custom", str(TRADE_QTY), price
        )
        logger.info(f"Buy order placed: {TRADE_QTY} @ ${price}")

        match = db_client.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
        assert match, "Orders did not match — no MatchedTradeApproval row for this buyer/seller"
        assert match["approvalStatus"] == "PENDING", f"Unexpected status: {match['approvalStatus']}"
        assert int(match["numberOfShares"]) == TRADE_QTY
        assert f"{match['price']:.2f}" == price
        logger.info(f"Match found: id={match['id']}, matchId={match['matchId']}")

        admin_api.approve_secondary_trades([match["id"]])

        trade = db_client.wait_for_secondary_trade(match["matchId"])
        assert trade, f"No SecondaryBuyOrder row after approving match {match['matchId']}"
        assert trade["noOfShares"] == TRADE_QTY
        assert f"{trade['executedSharePrice']:.2f}" == price
        assert db_client.get_holding_shares(seller_id, SM_PROPERTY_ID) == seller_before - TRADE_QTY
        assert db_client.get_holding_shares(buyer_id, SM_PROPERTY_ID) == buyer_before + TRADE_QTY
        logger.info(f"Trade settled: SecondaryBuyOrder id={trade['id']}")

    def test_buy_ownership_exceed(self, secondary_non_mutating_user: Page):
        """Negative: one share above the 9.8% Max is rejected inline and the order cannot be previewed."""
        buy_flow = S_buy_flow(secondary_non_mutating_user, SM_PROPERTY_NAME)
        buy_flow.open_buy_form()

        max_shares = int(float(buy_flow.click_max_shares()))
        buy_flow.enter_price("custom", f"{TRADE_PRICE:.2f}")
        logger.info(f"Max allowed shares for {SM_PROPERTY_NAME}: {max_shares}")
        expect(buy_flow.form_error).to_be_hidden()

        buy_flow.enter_share_quantity("custom", str(max_shares + 1))
        expect(buy_flow.form_error).to_have_text(BUY_OWNERSHIP_EXCEEDED_MESSAGE)
        expect(buy_flow.preview_order).to_be_disabled()

    def test_sell_ownership_exceed(self, secondary_non_mutating_user: Page):
        """Negative: selling one share more than held is rejected inline and the order cannot be previewed."""
        sell_flow = S_sell_flow(secondary_non_mutating_user, SM_PROPERTY_NAME)
        sell_flow.open_sell_form()

        held = int(float(sell_flow.click_all_shares()))
        sell_flow.enter_price("custom", f"{TRADE_PRICE:.2f}")
        logger.info(f"Shares held in {SM_PROPERTY_NAME}: {held}")
        expect(sell_flow.form_error).to_be_hidden()

        sell_flow.enter_share_quantity("custom", str(held + 1))
        expect(sell_flow.form_error).to_have_text(SELL_OWNERSHIP_EXCEEDED_MESSAGE.format(held=held))
        expect(sell_flow.preview_order).to_be_disabled()

# Secondary Property - RB Frame Investors
# sen@yopmail.com
# e2@yopmail.com
# dc22@yopmail.com
# tyg@yopmail.com


# Fee rules: flat $2.50 platform fee per order (deducted from a sell, added to a buy) and a 1% transaction fee on the
# shares actually filled. A partially filled sell pays the platform fee once, on its first fill only.
PLATFORM_FEE = Decimal("2.50")
TRANSACTION_FEE_RATE = Decimal("0.01")


def _cents(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@pytest.mark.mutating
class TestPartialFill:
    def test_partial_fill_charges_platform_fee_once(self, admin_api, aged_trading_pair, trading_pair, db_client):
        """Sell 10, a buyer takes 5, then another 5. Seller: 1st payout pays the platform fee, the 2nd does not."""
        qty, fill_qty = 10, 5
        price = f"{TRADE_PRICE:.2f}"
        filled_amount = Decimal(fill_qty) * Decimal(price)
        transaction_fee = _cents(filled_amount * TRANSACTION_FEE_RATE)

        # Earlier trades move shares from one trader to the other, so sell from whoever holds enough
        pages = {TRADER_A["user_id"]: trading_pair["seller"], TRADER_B["user_id"]: trading_pair["buyer"]}
        seller_id = next(
            (uid for uid in pages if db_client.get_holding_shares(uid, SM_PROPERTY_ID) >= qty), None
        )
        if seller_id is None:
            pytest.skip(f"Neither trader holds {qty} shares of {SM_PROPERTY_NAME} to sell")
        buyer_id = next(uid for uid in pages if uid != seller_id)
        seller_page, buyer_page = pages[seller_id], pages[buyer_id]
        seller_before = db_client.get_holding_shares(seller_id, SM_PROPERTY_ID)
        buyer_before = db_client.get_holding_shares(buyer_id, SM_PROPERTY_ID)

        S_sell_flow(seller_page, SM_PROPERTY_NAME).create_sell_order("custom", "custom", str(qty), price)
        orders = S_open_orders(seller_page, SM_PROPERTY_NAME)
        orders.dismiss_result_modal()
        buyer_orders = S_open_orders(buyer_page, SM_PROPERTY_NAME)
        try:
            payouts = []
            for fill in (1, 2):
                started = db_client.now()
                S_portfolio_buy_flow(buyer_page, SM_PROPERTY_NAME).create_buy_order(
                    "custom", "custom", str(fill_qty), price
                )
                buyer_orders.dismiss_result_modal()
                match = db_client.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
                assert match, f"Fill {fill}: bid did not match the resting ask"
                assert int(match["numberOfShares"]) == fill_qty
                admin_api.approve_secondary_trades([match["id"]])
                assert db_client.wait_for_secondary_trade(match["matchId"]), f"Fill {fill}: trade not settled"

                buyer_charge = db_client.wait_for_transfer(match["matchId"], buyer_id, "Bought")
                payout = db_client.wait_for_transfer(match["matchId"], seller_id, "Sold")
                assert buyer_charge and payout, f"Fill {fill}: missing Transfer rows"
                payouts.append(payout)

                # Buyer: every bid is its own order, so each pays the platform fee, added on top
                assert buyer_charge["amount"] == filled_amount + PLATFORM_FEE + transaction_fee
                assert payout["transactionFees"] == transaction_fee

                if fill == 1:
                    seller_page.goto(PORTFOLIO_URL)
                    expect(orders.order_rows("Sell", price).filter(has_text="50.00% filled").first).to_be_visible(
                        timeout=TIMEOUT_MEDIUM
                    )

            first, second = payouts
            assert first["platformFees"] == PLATFORM_FEE
            assert first["amount"] == filled_amount - PLATFORM_FEE - transaction_fee
            assert second["platformFees"] == 0, "Platform fee was charged again on the second fill"
            assert second["amount"] == filled_amount - transaction_fee

            assert db_client.get_holding_shares(seller_id, SM_PROPERTY_ID) == seller_before - qty
            assert db_client.get_holding_shares(buyer_id, SM_PROPERTY_ID) == buyer_before + qty
            seller_page.goto(PORTFOLIO_URL)
            expect(orders.order_rows("Sell", price)).to_have_count(0, timeout=TIMEOUT_MEDIUM)
        finally:
            # A failed run must not leave the unfilled part of the ask resting on the book
            seller_page.goto(PORTFOLIO_URL)
            seller_page.wait_for_load_state("networkidle")
            if orders.order_rows("Sell", price).count():
                orders.cancel_order("Sell", price)
