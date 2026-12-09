"""My Assets -> property page (/portfolio/assets/<propertyId>): the figures on the page agree with each other and with the
Portfolio list row. Read-only: it places no orders and does not touch the DB."""
import re
import logging
import pytest
from decimal import Decimal as D
from realbricks.conftest import _login
from realbricks.Configs.constants import PORTFOLIO_URL, TIMEOUT_LONG
from realbricks.Page.portfolio_asset_page import PortfolioAssetPage, money
from realbricks.test_data.secondary_trade_data import TRADER_A

logger = logging.getLogger(__name__)
PROPERTIES = {281: "Woodside", 288: "Entity Prop 2"}   # both held by TRADER_A
CENT = D("0.01")


@pytest.fixture(scope="module")
def holder_page(browser):
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = _login(ctx.new_page(), TRADER_A)
    page.wait_for_url(lambda u: "enterpin" not in u and "/login" not in u, timeout=30000)
    yield page
    ctx.close()


@pytest.fixture
def asset(holder_page, request):
    pid = request.param
    p = PortfolioAssetPage(holder_page)
    p.open(pid)
    return pid, p.figures()


def _list_row(page, name) -> dict:
    """The property's row in Portfolio -> My Assets: total value, gain, quantity, avg price, best bid, volume."""
    page.goto(PORTFOLIO_URL)
    row = page.locator("tr").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s")).first
    row.wait_for(timeout=TIMEOUT_LONG)
    page.wait_for_timeout(2000)
    cells = [c.strip() for c in row.inner_text().split("\t") if c.strip()]
    cells = [c for c in cells if c != "Trade"]
    vals = cells[-6:]   # total value, total gain, quantity, avg price, best bid, volume
    assert len(vals) == 6, f"unexpected My Assets row: {cells}"
    return dict(total_value=money(vals[0]), total_gain=money(vals[1]), quantity=int(vals[2]),
                avg_price=money(vals[3]), best_bid=money(vals[4]), volume=money(vals[5]))


@pytest.mark.parametrize("asset", list(PROPERTIES), indirect=True, ids=lambda p: PROPERTIES[p])
class TestAssetPageCalculations:
    def test_position_equals_total_investment(self, asset):
        _, f = asset
        assert f["position"] == f["total_investment"]

    def test_gain_figures_agree(self, asset):
        """Header gain and the Investment summary gain are the same number, and the % is gain / position."""
        _, f = asset
        assert f["position_gain"] == f["total_gain"]
        expected_pct = (f["total_gain"] / f["position"] * 100) if f["position"] else D(0)
        assert abs(f["position_gain_pct"] - expected_pct) <= D("0.1"), (
            f"gain % shows {f['position_gain_pct']}, gain/position gives {expected_pct:.2f}")

    def test_position_is_quantity_times_average_price(self, asset):
        """The average price is displayed to the cent, so allow half a cent per share."""
        _, f = asset
        assert abs(f["position"] - f["quantity"] * f["avg_price"]) <= f["quantity"] * D("0.005") + CENT

    def test_share_data_is_sane(self, asset):
        _, f = asset
        assert f["highest_bid"] <= f["lowest_ask"], "crossed book: the highest bid is above the lowest ask"
        assert f["week52_low"] <= f["week52_high"]

    def test_matches_portfolio_list_row(self, asset, holder_page):
        pid, f = asset
        r = _list_row(holder_page, PROPERTIES[pid])
        bad = []
        for label, page_val, list_val in (("total value", f["position"], r["total_value"]), ("total gain", f["total_gain"], r["total_gain"]),
                                          ("quantity", f["quantity"], r["quantity"]), ("avg price", f["avg_price"], r["avg_price"]),
                                          ("portfolio volume", f["portfolio_volume"], r["volume"])):
            if D(page_val) != D(list_val):
                bad.append(f"{label}: asset page {page_val}, list {list_val}")
        assert not bad, "; ".join(bad)

    @pytest.mark.xfail(strict=True, reason="Suspected defect: the Portfolio list 'Best bid' column shows the 52 week HIGH (99.00 / 12.00), "
                                           "not the highest bid on the property page (10.01 / 10.10). Remove once the dev team confirms and fixes.")
    def test_best_bid_in_list_matches_highest_bid(self, asset, holder_page):
        pid, f = asset
        r = _list_row(holder_page, PROPERTIES[pid])
        assert r["best_bid"] == f["highest_bid"], f"list 'Best bid' {r['best_bid']}, asset page 'Highest bid' {f['highest_bid']}"


@pytest.mark.parametrize("asset", list(PROPERTIES), indirect=True, ids=lambda p: PROPERTIES[p])
def test_figures_match_holdings_in_db(asset, db_client):
    """Read-only: every figure on the page against the user's UserPropertyHoldings row."""
    pid, f = asset
    h = db_client.fetch_one(
        'SELECT "noOfShares", "averagePrice", "totalInvestmentAmount", "realizedGain", "equity" FROM public."UserPropertyHoldings" '
        'WHERE "userId"=%s AND "propertyId"=%s AND "deletedAt" IS NULL', (int(TRADER_A["user_id"]), pid))
    assert h, f"TRADER_A has no holdings row for property {pid}"
    bad = []
    for label, shown, stored in (
        ("quantity", D(f["quantity"]), D(h["noOfShares"])),
        ("position", f["position"], D(h["totalInvestmentAmount"]).quantize(CENT)),
        ("total investment", f["total_investment"], D(h["totalInvestmentAmount"]).quantize(CENT)),
        ("avg price", f["avg_price"], D(h["averagePrice"]).quantize(CENT)),
        ("total gain", f["total_gain"], D(h["realizedGain"]).quantize(CENT)),
        ("equity %", f["equity"], D(h["equity"]).quantize(D("0.1"))),
    ):
        if abs(shown - stored) > CENT:
            bad.append(f"{label}: page {shown}, DB {stored}")
    assert not bad, "; ".join(bad)
