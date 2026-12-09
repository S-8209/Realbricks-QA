"""Platform-fee race: a big order filled by two smaller orders, with both matches approved by two SEPARATE requests
sent at the same instant (not one bulk request). Runs the seller side and the buyer-side mirror, several times each,
because the historic failures were intermittent and clustered on fills 1-2 seconds apart.

Rule under test: the $2.50 platform fee is charged once per order per side; later fills of that order show $0.00.
"""
import logging
from decimal import Decimal
import pytest
from realbricks.Page.secondary_market_flow import S_open_orders
from realbricks.test_data.secondary_trade_data import TRADER_A, TRADER_B, SM_PROPERTY_NAME, SM_PROPERTY_ID, TRADE_PRICE
from realbricks.Utils.secondary_helpers import BIG_QTY, FILLS, approve_in_parallel, cancel_if_still_open, place_order

logger = logging.getLogger(__name__)
PLATFORM_FEE = Decimal("2.50")
REPEATS = 3




@pytest.mark.mutating
@pytest.mark.parametrize("big_side", ["seller", "buyer"])
def test_parallel_approvals_charge_platform_fee_once(big_side, admin_api, aged_trading_pair, trading_pair, db_client):
    price = f"{TRADE_PRICE:.2f}"
    a_id, b_id = int(TRADER_A["user_id"]), int(TRADER_B["user_id"])
    pages = {a_id: trading_pair["seller"], b_id: trading_pair["buyer"]}

    runs, failures = [], []
    for i in range(1, REPEATS + 1):
        # Shares bought in the previous iteration are inside the resale hold until aged, as aged_trading_pair does at the start
        for uid in pages:
            db_client.backdate_secondary_purchases(uid)
        # Whoever holds more sells this time, so shares move back and forth instead of draining one account
        holdings = {u: db_client.get_holding_shares(u, SM_PROPERTY_ID) for u in pages}
        seller_id = max(holdings, key=holdings.get)
        buyer_id = next(u for u in pages if u != seller_id)
        if holdings[seller_id] < BIG_QTY:
            pytest.skip(f"Neither trader holds {BIG_QTY} shares of {SM_PROPERTY_NAME}: {holdings}")
        seller_page, buyer_page = pages[seller_id], pages[buyer_id]
        # seller-big: the seller posts the big ask, the buyer takes it in two bites. buyer-big: the buyer posts the big bid,
        # the seller fills it with two asks.
        big_id, big_page, big_type, big_kind = (
            (seller_id, seller_page, "Sold", "sell") if big_side == "seller" else (buyer_id, buyer_page, "Bought", "buy")
        )
        small_page, small_kind = (buyer_page, "buy") if big_side == "seller" else (seller_page, "sell")
        orders = S_open_orders(big_page, SM_PROPERTY_NAME)
        try:
            place_order(big_page, big_kind, BIG_QTY, price)
            matches = []
            for qty in FILLS:
                started = db_client.now()
                place_order(small_page, small_kind, qty, price)
                m = db_client.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
                assert m and int(m["numberOfShares"]) == qty, f"run {i}: fill of {qty} did not match"
                matches.append(m)
            approve_in_parallel(admin_api, [m["id"] for m in matches])   # two requests released together
            rows = []
            for m in matches:
                assert db_client.wait_for_secondary_trade(m["matchId"]), f"run {i}: match {m['id']} did not settle"
                t = db_client.wait_for_transfer(m["matchId"], big_id, big_type)
                ap = db_client.fetch_one('SELECT "createdAt", "approvedAt" FROM public."MatchedTradeApproval" WHERE id=%s', (m["id"],))
                rows.append(dict(match=m["id"], shares=int(m["numberOfShares"]), transfer=t["id"], platform=t["platformFees"], amount=t["amount"], approved_at=ap["approvedAt"]))
            gap_ms = abs((rows[0]["approved_at"] - rows[1]["approved_at"]).total_seconds()) * 1000
            charged = [r for r in rows if r["platform"] == PLATFORM_FEE]
            ok = len(charged) == 1 and all(r["platform"] in (Decimal("0"), PLATFORM_FEE) for r in rows)
            print(f"\nRESULT big={big_side} run={i} approval_gap={gap_ms:.0f}ms | " +
                  " | ".join(f"match {r['match']} ({r['shares']}sh) transfer {r['transfer']} platform {r['platform']} amount {r['amount']}" for r in rows) +
                  f" -> {'PASS' if ok else 'FAIL'}")
            runs.append((i, gap_ms, ok))
            if not ok:
                failures.append(f"run {i}: platform fees {[str(r['platform']) for r in rows]} (transfers {[r['transfer'] for r in rows]}, gap {gap_ms:.0f}ms)")
        finally:
            cancel_if_still_open(orders, "Sell" if big_kind == "sell" else "Buy", price)
    print(f"\nSUMMARY big={big_side}: {sum(1 for r in runs if r[2])}/{len(runs)} passed; gaps ms: {[round(r[1]) for r in runs]}")
    assert not failures, f"Double/missing platform fee on the big {big_side} order: " + "; ".join(failures)
