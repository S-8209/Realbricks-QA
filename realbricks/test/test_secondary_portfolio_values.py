"""Portfolio values before/after a secondary trade completes (admin approval): wallet balance, shares investments,
total account value and Woodside holdings, for BOTH the buyer and the seller. Figures come from the
Balances & Transactions cards and are cross-checked against the Transfer rows and Holdings in the DB."""
import logging
from decimal import Decimal as D
import pytest
from realbricks.Configs.constants import BASE_URL
from realbricks.Page.balance_transaction import balance_and_transaction
from realbricks.Page.secondary_market_flow import S_sell_flow, S_portfolio_buy_flow, S_open_orders
from realbricks.Utils.utils import clean_value
from realbricks.test.test_secondary_fee_race import _place  # retries a Place order click that did not register
from realbricks.test.test_secondary_open_orders import _cancel_if_still_open
from realbricks.test_data.secondary_trade_data import TRADER_A, TRADER_B, SM_PROPERTY_NAME, SM_PROPERTY_ID, TRADE_PRICE, TRADE_QTY

logger = logging.getLogger(__name__)


def _cards(page) -> dict:
    h = balance_and_transaction(page)
    page.goto(f"{BASE_URL}/account/transactions")
    h.loc_wallet_balance.wait_for(timeout=30000)
    page.wait_for_timeout(2500)   # cards render $0.00 first, then fill in
    c = h.account_balances()
    return {k: D(str(clean_value(v))) for k, v in c.items()}


@pytest.mark.smoke
@pytest.mark.mutating
def test_portfolio_values_change_after_secondary_trade(admin_api, aged_trading_pair, trading_pair, db_client):
    price, qty = f"{TRADE_PRICE:.2f}", TRADE_QTY
    pages = {int(TRADER_A["user_id"]): trading_pair["seller"], int(TRADER_B["user_id"]): trading_pair["buyer"]}
    holdings = {u: db_client.get_holding_shares(u, SM_PROPERTY_ID) for u in pages}
    seller_id = max(holdings, key=holdings.get)
    buyer_id = next(u for u in pages if u != seller_id)
    seller_page, buyer_page = pages[seller_id], pages[buyer_id]

    avg_price = D(str(db_client.fetch_one(
        'SELECT "averagePrice" AS p FROM public."UserPropertyHoldings" WHERE "userId"=%s AND "propertyId"=%s AND "deletedAt" IS NULL',
        (seller_id, SM_PROPERTY_ID))["p"]))   # the shares card is cost basis: shares x average price
    before = {"seller": _cards(seller_page), "buyer": _cards(buyer_page)}
    _place(seller_page, "sell", qty, price)
    try:
        started = db_client.now()
        _place(buyer_page, "buy", qty, price)
        m = db_client.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
        assert m and int(m["numberOfShares"]) == qty
        pending = {"seller": _cards(seller_page), "buyer": _cards(buyer_page)}   # matched, not yet approved
        admin_api.approve_secondary_trades([m["id"]])
        assert db_client.wait_for_secondary_trade(m["matchId"]), "trade did not settle"
        bt = db_client.wait_for_transfer(m["matchId"], buyer_id, "Bought")
        st = db_client.wait_for_transfer(m["matchId"], seller_id, "Sold")
    finally:
        _cancel_if_still_open(S_open_orders(seller_page, SM_PROPERTY_NAME), "Sell", price)
    buyer_page.reload(); seller_page.reload()
    after = {"seller": _cards(seller_page), "buyer": _cards(buyer_page)}

    delta = {r: {k: after[r][k] - before[r][k] for k in before[r]} for r in before}
    print(f"\nRESULT trade {qty} x {price} match {m['id']} buyer credit {bt['amount']} seller debit {st['amount']}")
    for r in ("buyer", "seller"):
        print(f"RESULT {r}: before {dict(before[r])} | pending {dict(pending[r])} | after {dict(after[r])} | delta {dict(delta[r])}")

    tol = D("0.01")
    bad = []
    if abs(delta["buyer"]["wallet_balance"] + D(str(bt["amount"]))) > tol:
        bad.append(f"buyer wallet moved {delta['buyer']['wallet_balance']}, expected -{bt['amount']}")
    if abs(delta["seller"]["wallet_balance"] - D(str(st["amount"]))) > tol:
        bad.append(f"seller wallet moved {delta['seller']['wallet_balance']}, expected +{st['amount']}")
    # Buyer's shares enter at the trade price; the seller's leave at their average purchase price
    if abs(delta["buyer"]["shares_investments"] - D(price) * qty) > tol:
        bad.append(f"buyer shares investments moved {delta['buyer']['shares_investments']}, expected +{D(price) * qty}")
    if abs(delta["seller"]["shares_investments"] + avg_price * qty) > tol:
        bad.append(f"seller shares investments moved {delta['seller']['shares_investments']}, expected -{avg_price * qty:.2f}")
    for r in ("buyer", "seller"):
        parts = delta[r]["wallet_balance"] + delta[r]["shares_investments"]
        if abs(delta[r]["total_account_value"] - parts) > tol:
            bad.append(f"{r} total account value moved {delta[r]['total_account_value']} but wallet + shares moved {parts}")
    assert db_client.get_holding_shares(buyer_id, SM_PROPERTY_ID) == holdings[buyer_id] + qty
    assert db_client.get_holding_shares(seller_id, SM_PROPERTY_ID) == holdings[seller_id] - qty
    assert not bad, "; ".join(bad)
