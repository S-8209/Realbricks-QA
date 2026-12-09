"""Secondary market fees: the $2.50 platform fee and the 1% transaction fee, checked against stored Transfer rows.

Platform fee (RDS-1044): charged once per order per side. A big order (20 shares) filled by two small orders (10 and 10)
carries the $2.50 on exactly one fill, whatever order the fills are approved in.

Rounding datasets (RDS-1030 / RDS-1044), run as fresh staging trades:
Fee = price x shares x 0.01 rounded ROUND_HALF_DOWN (an exact half cent rounds down, anything above rounds up).
Buyer credit = value + fee + buyer platform fee; seller debit = value - fee - seller platform fee.
Dataset 2 (7.50 x 1 = $7.50) cannot be placed: the form enforces a $10 minimum transaction amount.
"""
import logging
from decimal import Decimal, Decimal as D, ROUND_FLOOR, ROUND_CEILING
import pytest
from realbricks.conftest import _login
from realbricks.Configs.constants import SPARE_SECONDARY_USER
from realbricks.Page.secondary_market_flow import S_sell_flow, S_portfolio_buy_flow, S_open_orders
from realbricks.test_data.secondary_trade_data import (
    TRADER_A, TRADER_B, SM_PROPERTY_NAME, SM_PROPERTY_ID, TRADE_PRICE,
)
from realbricks.Utils.secondary_helpers import approve_in_parallel, cancel_if_still_open, place_order

logger = logging.getLogger(__name__)
PLATFORM = D("2.50")
BIG_QTY, FILLS = 20, (10, 10)


# ── RDS-1044: platform fee once per order per side ─────────────────────────────────────────────────────────────

@pytest.mark.ticket("RDS-1044")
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
            approve_in_parallel(admin_api, [m["id"] for m in matches])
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
        charged = [r for r in rows if r["platform_fee"] == PLATFORM]
        assert len(charged) == 1, (
            f"Platform fee charged on {len(charged)} of {len(rows)} fills of the big {big_side} order: "
            f"{[(r['transfer_id'], str(r['platform_fee'])) for r in rows]}"
        )
        assert all(r["platform_fee"] in (Decimal("0"), PLATFORM) for r in rows)
    finally:
        cancel_if_still_open(big_orders, "Sell" if big_side == "seller" else "Buy", price)


# ── RDS-1030 / RDS-1044: fee rounding datasets ─────────────────────────────────────────────────────────────────

def _match(db, buyer_id, seller_id, qty):
    started = db.now()
    return started


def _wait_match(db, started, buyer_id, seller_id, qty):
    m = db.wait_for_matched_trade(buyer_id, seller_id, SM_PROPERTY_ID, since=started)
    assert m, f"No match for {qty} shares"
    assert int(m["numberOfShares"]) == qty
    return m


def _settle_info(db, match, buyer_id, seller_id):
    assert db.wait_for_secondary_trade(match["matchId"]), f"Match {match['id']} did not settle"
    buyer = db.wait_for_transfer(match["matchId"], buyer_id, "Bought")
    seller = db.wait_for_transfer(match["matchId"], seller_id, "Sold")
    m = db.fetch_one('SELECT "createdAt", "approvedAt" FROM public."MatchedTradeApproval" WHERE id=%s', (match["id"],))
    return dict(match_id=match["id"], shares=int(match["numberOfShares"]), buyer_txn=buyer["id"], seller_txn=seller["id"],
                buyer_fee=buyer["transactionFees"], seller_fee=seller["transactionFees"],
                buyer_platform=buyer["platformFees"], seller_platform=seller["platformFees"],
                buyer_credit=buyer["amount"], seller_debit=seller["amount"], matched_at=m["createdAt"], approved_at=m["approvedAt"])


SINGLE = {  # name -> (shares, price, expected fee, expected buyer credit, expected seller debit)
    "D1_exact_half": ("2", "14.75", "0.29", "32.29", "26.71"),
    "D3_just_above_half": ("1", "50.51", "0.51", "53.52", "47.50"),
}


@pytest.mark.ticket("RDS-1030", "RDS-1044")
@pytest.mark.mutating
@pytest.mark.parametrize("name", list(SINGLE))
def test_single_fill_rounding(name, admin_api, aged_trading_pair, trading_pair, db_client):
    qty, price, fee, credit, debit = SINGLE[name]
    seller_id, buyer_id = int(TRADER_A["user_id"]), int(TRADER_B["user_id"])  # A sells, B buys
    seller_page, buyer_page = trading_pair["seller"], trading_pair["buyer"]
    place_order(seller_page, "sell", qty, price)
    try:
        started = db_client.now()
        place_order(buyer_page, "buy", qty, price)
        match = _wait_match(db_client, started, buyer_id, seller_id, int(qty))
        admin_api.approve_secondary_trades([match["id"]])
        r = _settle_info(db_client, match, buyer_id, seller_id)
    finally:
        cancel_if_still_open(S_open_orders(seller_page, SM_PROPERTY_NAME), "Sell", price)
    print(f"\nRESULT {name} {qty} x {price}: {r}")
    bad = []
    for label, got, want in (("buyer fee", r["buyer_fee"], fee), ("seller fee", r["seller_fee"], fee),
                            ("buyer platform", r["buyer_platform"], "2.50"), ("seller platform", r["seller_platform"], "2.50"),
                            ("buyer credit", r["buyer_credit"], credit), ("seller debit", r["seller_debit"], debit)):
        if D(str(got)) != D(want):
            bad.append(f"{label}: stored {got}, expected {want}")
    assert not bad, f"{name} (buyer txn {r['buyer_txn']}, seller txn {r['seller_txn']}): " + "; ".join(bad)


@pytest.mark.ticket("RDS-1030", "RDS-1044")
@pytest.mark.mutating
def test_dataset4_race_and_rounding(admin_api, aged_trading_pair, trading_pair, browser, db_client):
    """Seller sells 40 @ 8.50. Buyer B buys 5, buyer C (A) buys 35. The 35-share fill is approved first."""
    price = "8.50"
    b_id, c_id = int(TRADER_B["user_id"]), int(TRADER_A["user_id"])
    seller_id = db_client.fetch_one('SELECT id FROM public."User" WHERE lower(email)=lower(%s)', (SPARE_SECONDARY_USER["email"],))["id"]
    ctx = browser.new_context()
    seller_page = _login(ctx.new_page(), SPARE_SECONDARY_USER)
    try:
        place_order(seller_page, "sell", 40, price)
        s1 = db_client.now(); place_order(trading_pair["buyer"], "buy", 5, price)
        m5 = _wait_match(db_client, s1, b_id, seller_id, 5)
        s2 = db_client.now(); place_order(trading_pair["seller"], "buy", 35, price)
        m35 = _wait_match(db_client, s2, c_id, seller_id, 35)
        for m in (m35, m5):  # 35-share fill first, then the 5-share fill
            admin_api.approve_secondary_trades([m["id"]])
            assert db_client.wait_for_secondary_trade(m["matchId"]), f"Match {m['id']} did not settle"
        r5 = _settle_info(db_client, m5, b_id, seller_id)
        r35 = _settle_info(db_client, m35, c_id, seller_id)
    finally:
        try:
            cancel_if_still_open(S_open_orders(seller_page, SM_PROPERTY_NAME), "Sell", price)
        finally:
            ctx.close()
    print(f"\nRESULT D4 5-share : {r5}\nRESULT D4 35-share: {r35}")
    carried = "35-share fill (first approved)" if r35["seller_platform"] == PLATFORM else ("5-share fill (first matched)" if r5["seller_platform"] == PLATFORM else "neither")
    gap = (r5["approved_at"] - r35["approved_at"]).total_seconds()
    print(f"RESULT D4 seller platform fee carried by: {carried} | approval gap {gap:g}s | matched gap {(r35['matched_at'] - r5['matched_at']).total_seconds():g}s")
    bad = []
    for label, got, want in (("5 buyer fee", r5["buyer_fee"], "0.42"), ("5 seller fee", r5["seller_fee"], "0.42"), ("5 buyer platform", r5["buyer_platform"], "2.50"),
                            ("5 buyer credit", r5["buyer_credit"], "45.42"), ("35 buyer fee", r35["buyer_fee"], "2.97"), ("35 seller fee", r35["seller_fee"], "2.97"),
                            ("35 buyer platform", r35["buyer_platform"], "2.50"), ("35 buyer credit", r35["buyer_credit"], "302.97")):
        if D(str(got)) != D(want): bad.append(f"{label}: stored {got}, expected {want}")
    fees = sorted([r5["seller_platform"], r35["seller_platform"]])
    if fees != [D("0"), PLATFORM]:
        bad.append(f"seller platform fees {r5['seller_platform']}/{r35['seller_platform']}: need exactly one 2.50 and one 0.00")
    else:
        want5, want35 = (("42.08", "292.03") if r35["seller_platform"] == PLATFORM else ("39.58", "294.53"))
        for label, got, want in (("5 seller debit", r5["seller_debit"], want5), ("35 seller debit", r35["seller_debit"], want35)):
            if D(str(got)) != D(want): bad.append(f"{label}: stored {got}, expected {want}")
    assert not bad, f"Dataset 4 (txns 5-share buyer {r5['buyer_txn']}/seller {r5['seller_txn']}, 35-share buyer {r35['buyer_txn']}/seller {r35['seller_txn']}): " + "; ".join(bad)


# Values that failed before the rounding fix
PRE_FIX_FAILURES = {  # case -> (shares, price, where it failed, stored before the fix)
    "C1_staging_12330": ("5", "10.10", "staging 12330", "credit 53.51 / debit 49.99"),
    "C2_staging_12332_prod_34381": ("25", "4.90", "staging 12332, prod 34381 + 34309", "credit 126.23 / debit 118.77"),
    "C3_prod_34343": ("5", "5.90", "prod 34343", "credit 32.30 / debit 29.20"),
    "C5_prod_34161": ("6", "7.75", "prod 34161", "credit 49.47 / debit 43.53"),
    "C6_prod_34092": ("17", "9.50", "prod 34092", "credit 165.62 / debit 159.89"),
    "C7_staging_7392": ("5", "10.91", "staging 7392", "credit 57.60, fee 0.55"),
}


def fee_third_digit_5_or_less_rounds_down(unrounded: D) -> D:
    """Confirmed rule: a third decimal digit of 0-5 rounds down, 6-9 rounds up."""
    third = int((unrounded * 1000).to_integral_value(rounding=ROUND_FLOOR)) % 10
    cent = D("0.01")
    return unrounded.quantize(cent, rounding=ROUND_FLOOR if third <= 5 else ROUND_CEILING)


@pytest.mark.ticket("RDS-1030", "RDS-1044")
@pytest.mark.smoke
@pytest.mark.mutating
@pytest.mark.parametrize("case", list(PRE_FIX_FAILURES))
def test_values_that_failed_before_the_fix(case, admin_api, aged_trading_pair, trading_pair, db_client):
    qty, price, origin, before = PRE_FIX_FAILURES[case]
    value = D(qty) * D(price)
    fee = fee_third_digit_5_or_less_rounds_down(value * D("0.01"))
    exp_credit, exp_debit = value + fee + PLATFORM, value - fee - PLATFORM

    pages = {int(TRADER_A["user_id"]): trading_pair["seller"], int(TRADER_B["user_id"]): trading_pair["buyer"]}
    holdings = {uid: db_client.get_holding_shares(uid, SM_PROPERTY_ID) for uid in pages}
    seller_id = max(holdings, key=holdings.get)
    if holdings[seller_id] < int(qty):
        pytest.skip(f"Neither trader holds {qty} shares ({holdings})")
    buyer_id = next(u for u in pages if u != seller_id)
    seller_page, buyer_page = pages[seller_id], pages[buyer_id]

    place_order(seller_page, "sell", qty, price)
    try:
        started = db_client.now()
        place_order(buyer_page, "buy", qty, price)
        match = _wait_match(db_client, started, buyer_id, seller_id, int(qty))
        admin_api.approve_secondary_trades([match["id"]])
        r = _settle_info(db_client, match, buyer_id, seller_id)
    finally:
        cancel_if_still_open(S_open_orders(seller_page, SM_PROPERTY_NAME), "Sell", price)
    print(f"\\nRESULT {case} ({origin}) {qty} x {price} = {value} | unrounded {value * D('0.01')} -> rule fee {fee} | "
        f"before the fix: {before} | now: fee {r['buyer_fee']}/{r['seller_fee']} credit {r['buyer_credit']} debit {r['seller_debit']} "
        f"(txns buyer {r['buyer_txn']} / seller {r['seller_txn']})")
    bad = []
    for label, got, want in (("buyer fee", r["buyer_fee"], fee), ("seller fee", r["seller_fee"], fee), ("buyer platform", r["buyer_platform"], PLATFORM),
                            ("seller platform", r["seller_platform"], PLATFORM), ("buyer credit", r["buyer_credit"], exp_credit), ("seller debit", r["seller_debit"], exp_debit)):
        if D(str(got)) != D(str(want)):
            bad.append(f"{label}: stored {got}, expected {want}")
    assert not bad, f"{case} (buyer txn {r['buyer_txn']}, seller txn {r['seller_txn']}): " + "; ".join(bad)
