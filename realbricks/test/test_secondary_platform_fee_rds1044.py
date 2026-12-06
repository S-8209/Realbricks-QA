"""RDS-1044: the $2.50 platform fee is charged once per order per side.

A big order (20 shares) is filled by two small orders (10 and 10). Whatever order the fills are approved in,
exactly one fill of the big order may carry the $2.50 and the other must show $0.00.
"""
import logging
import threading
from decimal import Decimal
import pytest
import requests
from realbricks.Configs.constants import PORTFOLIO_URL, ADMIN_API_BASE_URL
from realbricks.Page.secondary_market_flow import S_sell_flow, S_portfolio_buy_flow, S_open_orders
from realbricks.test.test_secondary_open_orders import _cancel_if_still_open
from realbricks.test_data.secondary_trade_data import (
    TRADER_A, TRADER_B, SM_PROPERTY_NAME, SM_PROPERTY_ID, TRADE_PRICE,
)

logger = logging.getLogger(__name__)

BIG_QTY, FILLS = 20, (10, 10)
PLATFORM_FEE = Decimal("2.50")


def _approve_in_parallel(admin_api, match_ids):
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


@pytest.mark.smoke
@pytest.mark.mutating
@pytest.mark.parametrize("approval", ["parallel", "simultaneous", "reversed", "normal"])
@pytest.mark.parametrize("big_side", ["seller", "buyer"])
def test_platform_fee_charged_once_on_big_order(
    big_side, approval, admin_api, aged_trading_pair, trading_pair, db_client
):
    price = f"{TRADE_PRICE:.2f}"
    traders = {
        TRADER_A["user_id"]: trading_pair["seller"],
        TRADER_B["user_id"]: trading_pair["buyer"],
    }
    # Earlier trades move shares around, so whoever holds BIG_QTY is the seller of the 40 (or the seller of 5 + 35)
    holder = next((u for u in traders if db_client.get_holding_shares(u, SM_PROPERTY_ID) >= BIG_QTY), None)
    if holder is None:
        pytest.skip(f"Neither trader holds {BIG_QTY} shares of {SM_PROPERTY_NAME}")
    other = next(u for u in traders if u != holder)
    seller_id, buyer_id = (holder, other)
    big_id, small_id = (seller_id, buyer_id) if big_side == "seller" else (buyer_id, seller_id)
    big_page, small_page = traders[big_id], traders[small_id]
    big_type = "Sold" if big_side == "seller" else "Bought"
    big_orders = S_open_orders(big_page, SM_PROPERTY_NAME)
    logger.info(f"Scenario big={big_side} approval={approval} | seller={seller_id} buyer={buyer_id}")

    def place(page, side, qty):
        if side == "sell":
            S_sell_flow(page, SM_PROPERTY_NAME).create_sell_order("custom", "custom", str(qty), price)
        else:
            S_portfolio_buy_flow(page, SM_PROPERTY_NAME).create_buy_order("custom", "custom", str(qty), price)
        S_open_orders(page, SM_PROPERTY_NAME).dismiss_result_modal()

    big_order_side = "sell" if big_side == "seller" else "buy"
    small_order_side = "buy" if big_side == "seller" else "sell"
    matches = []
    try:
        place(big_page, big_order_side, BIG_QTY)  # rests on the book first
        for qty in FILLS:
            started = db_client.now()
            place(small_page, small_order_side, qty)
            match = db_client.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
            assert match, f"Fill of {qty} did not match the big order"
            assert int(match["numberOfShares"]) == qty
            matches.append(match)
            logger.info(f"Matched {qty}: id={match['id']} matchId={match['matchId']}")

        order = list(reversed(matches)) if approval == "reversed" else matches
        if approval == "parallel":
            _approve_in_parallel(admin_api, [m["id"] for m in matches])
        elif approval == "simultaneous":
            # One bulk approval carrying both matches, as selecting both rows in the admin panel does
            admin_api.approve_secondary_trades([m["id"] for m in matches])
        else:
            for match in order:
                admin_api.approve_secondary_trades([match["id"]])
        for match in order:
            assert db_client.wait_for_secondary_trade(match["matchId"]), f"Match {match['id']} did not settle"

        rows = []
        for match in matches:
            t = db_client.wait_for_transfer(match["matchId"], big_id, big_type)
            assert t, f"No {big_type} Transfer for match {match['id']}"
            m = db_client.fetch_one('SELECT "createdAt", "approvedAt" FROM public."MatchedTradeApproval" WHERE id=%s', (match["id"],))
            rows.append(dict(shares=int(match["numberOfShares"]), match_id=match["id"], transfer_id=t["id"],
                             matched_at=m["createdAt"], approved_at=m["approvedAt"], platform_fee=t["platformFees"],
                             amount=t["amount"]))
        print(f"\nRESULT big={big_side} approval={approval} (approved in order: {[m['id'] for m in order]})")
        for r in rows:
            print("FILL", r)
        charged = [r for r in rows if r["platform_fee"] == PLATFORM_FEE]
        assert len(charged) == 1, (
            f"Platform fee charged on {len(charged)} of {len(rows)} fills of the big {big_side} order: "
            f"{[(r['transfer_id'], str(r['platform_fee'])) for r in rows]}"
        )
        assert all(r["platform_fee"] in (Decimal("0"), PLATFORM_FEE) for r in rows)
    finally:
        _cancel_if_still_open(big_orders, "Sell" if big_side == "seller" else "Buy", price)
