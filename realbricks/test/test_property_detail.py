import logging
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import pytest
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import TIMEOUT_MEDIUM
from realbricks.Page.property_detail_page import PropertyDetailPage
from realbricks.test_data.property_detail_data import PROPERTY_NAME

logger = logging.getLogger(__name__)


@pytest.fixture
def detail(logged_in_page: Page) -> PropertyDetailPage:
    page = PropertyDetailPage(logged_in_page, PROPERTY_NAME)
    page.open_from_invest()
    return page


class TestPropertyDetailPage:
    def test_opens_from_invest_card(self, detail):
        expect(detail.page).to_have_url(re.compile(r"/property/initial/\d+$"))
        expect(detail.header_name).to_have_text(PROPERTY_NAME)
        expect(detail.page.get_by_text("Initial Offering").first).to_be_visible()

    def test_back_link_returns_to_invest(self, detail):
        detail.safe_click(detail.back_to_properties.first, "Click View More Properties")
        expect(detail.card_title.first).to_be_visible(timeout=TIMEOUT_MEDIUM)
        assert "/property/" not in detail.page.url

    def test_summary_facts_are_present(self, detail):
        assert re.fullmatch(
            r"\s*\d+ bedrooms?\s*•\s*\d+ baths?\s*•\s*\d+ Sq\.Ft\s*•\s*Built \d{4}\s*•?\s*", detail.summary_line.inner_text()
        ), detail.summary_line.inner_text()
        for label in ("Property type", "Location", "Purchase price", "Monthly rent"):
            assert detail.value(label), f"'{label}' is empty"
        assert detail.money("Monthly rent") > 0
        assert "," in detail.value("Location"), "Location should read 'City, State'"

    def test_offering_details_are_consistent(self, detail):
        shares, price = detail.money("Total Shares"), detail.money("Initial Offering Price")
        remaining = detail.money("Shares Remaining")
        assert detail.money("Equity raised") == shares * price, "Equity raised != total shares x offering price"
        assert 0 <= remaining <= shares, f"Shares remaining {remaining} outside 0..{shares}"

    def test_offering_expenses_add_up(self, detail):
        expenses = [detail.money(label) for label in (
            "Improvements", "Closing, offering & holding costs", "Realbricks sourcing fee")]
        # 'Purchase price' appears in the header facts and again in the expenses; both must agree
        shown = {detail.to_decimal(v) for v in detail.values("Purchase price")}
        assert len(shown) == 1, f"Purchase price differs between sections: {shown}"
        purchase = shown.pop()
        assert detail.money("Total property cost") == purchase + sum(expenses)

    def test_leverage_matches_mortgage_share_of_cost(self, detail):
        mortgage, cost, leverage = detail.money("Mortgage amount"), detail.money("Total property cost"), detail.money("Leverage")
        expected = (mortgage / cost * 100) if cost else Decimal(0)
        assert abs(leverage - expected) <= Decimal("0.01"), f"Leverage {leverage}%, mortgage/cost gives {expected:.2f}%"

    def test_equity_raised_is_cost_less_mortgage(self, detail):
        assert detail.money("Equity raised") == detail.money("Total property cost") - detail.money("Mortgage amount")

    def test_buy_bar_agrees_with_offering_details(self, detail):
        """The sticky Buy bar repeats the share price and availability; both must match the offering details."""
        bar_price = detail.to_decimal(detail.page.get_by_text("Share Price").locator("xpath=following-sibling::*[1]").first.inner_text())
        assert bar_price == detail.money("Initial Offering Price")
        available = detail.page.get_by_text("Shares Available").locator("xpath=following-sibling::*[1]").first.inner_text().strip()
        assert available == ("Yes" if detail.money("Shares Remaining") > 0 else "No")

    def test_faq_items_expand_and_collapse(self, detail):
        titles = [t for t in detail.faq_titles() if t != "Important Information"]
        assert titles, "No FAQ items"
        item = detail.faq_item(titles[0])
        expect(item).not_to_have_class(re.compile("ant-collapse-item-active"))
        detail.toggle_faq(titles[0])
        expect(item).to_have_class(re.compile("ant-collapse-item-active"))
        detail.toggle_faq(titles[0])
        expect(item).not_to_have_class(re.compile("ant-collapse-item-active"))


PERFORMANCE = {  # option text -> (share appreciation, dividend yield)
    "High (6% share appreciation, 4% Dividends)": (Decimal("0.06"), Decimal("0.04")),
    "Average (4% share appreciation, 2% Dividends)": (Decimal("0.04"), Decimal("0.02")),
    "Low (2% share appreciation, 1% Dividends)": (Decimal("0.02"), Decimal("0.01")),
}
YEARS = 20


def _projected(amount: str, growth: Decimal, dividend: Decimal) -> Decimal:
    """Appreciation compounds yearly; dividends are paid out each year and not reinvested."""
    amt = Decimal(amount)
    return (amt * (1 + growth) ** YEARS + amt * dividend * YEARS).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class TestInvestmentCalculator:
    @pytest.mark.parametrize("amount", ["1000", "2500"])
    @pytest.mark.parametrize("option", list(PERFORMANCE))
    def test_projection_matches_formula(self, detail, option, amount):
        growth, dividend = PERFORMANCE[option]
        detail.set_investment_amount(amount)  # the option only takes effect once an amount is entered
        detail.choose_performance(option)
        expected = _projected(amount, growth, dividend)
        expect(detail.hypothetical_return).to_contain_text(f"{expected:,.2f}", timeout=TIMEOUT_MEDIUM)
        value, year = detail.projected_return()
        assert abs(value - expected) <= Decimal("0.01"), f"{option}: shown {value}, expected {expected}"
        assert year == datetime.now().year + YEARS

    def test_projection_scales_with_amount(self, detail):
        detail.set_investment_amount("1000")
        one, _ = detail.projected_return()
        detail.set_investment_amount("2000")
        expect(detail.hypothetical_return).not_to_contain_text(f"{one:,.2f}", timeout=TIMEOUT_MEDIUM)
        two, _ = detail.projected_return()
        assert abs(two - 2 * one) <= Decimal("0.02")

    def test_zero_amount_projects_zero(self, detail):
        detail.set_investment_amount("0")
        expect(detail.hypothetical_return).to_contain_text("0.00", timeout=TIMEOUT_MEDIUM)
        assert detail.projected_return()[0] == 0

    @pytest.mark.xfail(reason="App bug: a negative investment amount is accepted and shows '$-12.96 by 2046'", strict=True)
    def test_negative_amount_is_rejected(self, detail):
        detail.set_investment_amount("-5")
        detail.page.wait_for_timeout(1000)
        assert detail.page.get_by_text(re.compile(r"\$\s*-\d")).count() == 0


def _favorite_settles(detail, expected: bool, tries: int = 6) -> bool:
    """The saved list updates a moment after the click, so re-open Favorites until it shows the expected state."""
    for _ in range(tries):
        detail.page.wait_for_timeout(1500)
        if detail.is_favorited() == expected:
            return True
    return False


class TestPropertyDetailActions:
    def test_buy_button_asks_for_pin(self, detail):
        detail.safe_click(detail.buy_button, "Click Buy")
        expect(detail.pin_prompt).to_be_visible(timeout=TIMEOUT_MEDIUM)

    def test_book_a_call_opens_scheduling_page(self, detail):
        popup = detail.open_book_a_call()
        assert "book-a-call" in popup.url, popup.url
        assert "/property/" in detail.page.url, "The detail page should stay open behind the new tab"

    def test_view_all_opens_photo_gallery(self, detail):
        before = detail.visible_image_count()
        detail.safe_click(detail.view_all_photos, "Click View all")
        detail.page.wait_for_timeout(1500)
        assert detail.visible_image_count() > before, "No extra photos shown after View all"

    @pytest.mark.mutating
    def test_favorite_toggle_adds_and_removes(self, detail):
        """Favoriting changes the account's saved list, so it is always put back at the end."""
        url = detail.page.url
        if detail.is_favorited():
            pytest.skip(f"{PROPERTY_NAME} is already a favorite for this account")
        detail.page.goto(url)
        expect(detail.header_name).to_be_visible(timeout=TIMEOUT_MEDIUM)
        try:
            detail.toggle_favorite()
            assert _favorite_settles(detail, True), "Property is not on the Favorites page after favoriting"
            detail.page.goto(url)
            detail.toggle_favorite()
            assert _favorite_settles(detail, False), "Property is still a favorite after un-favoriting"
        finally:
            if detail.is_favorited():
                detail.page.goto(url)
                detail.toggle_favorite()
                _favorite_settles(detail, False)


class TestPropertyDetailMatchesDb:
    """Read-only: figures on the page against PropertyInfo / PropertyFinance for the same property."""

    def test_page_figures_match_db(self, detail, db_client):
        info = db_client.fetch_one('SELECT id, bed, bath, "sqFt", "yearBuild", "rentPerMonth", "totalShare" FROM public."PropertyInfo" '
                                   'WHERE name=%s AND "deletedAt" IS NULL', (PROPERTY_NAME,))
        fin = db_client.fetch_one('SELECT "perSharePrice", "mortgageAmount", "mortgageInterestRate", "equityRaised", leverage, "purchasePrice", '
                                  'improvements, "cohCosts", "sourcingFees", "totalCost" FROM public."PropertyFinance" '
                                  'WHERE "propertyInfoId"=%s AND "deletedAt" IS NULL', (info["id"],))
        D = Decimal
        assert detail.summary_line.inner_text().split("•")[0].strip() == f"{info['bed']} bedrooms"
        facts = re.findall(r"\d+", detail.summary_line.inner_text())
        assert [int(x) for x in facts] == [info["bed"], info["bath"], info["sqFt"], info["yearBuild"]]
        bad = []
        for label, shown, stored in (
            ("Monthly rent", detail.money("Monthly rent"), info["rentPerMonth"]),
            ("Total Shares", detail.money("Total Shares"), info["totalShare"]),
            ("Initial Offering Price", detail.money("Initial Offering Price"), fin["perSharePrice"]),
            ("Mortgage amount", detail.money("Mortgage amount"), fin["mortgageAmount"]),
            ("Mortgage interest rate", detail.money("Mortgage interest rate"), fin["mortgageInterestRate"]),
            ("Equity raised", detail.money("Equity raised"), fin["equityRaised"]),
            ("Leverage", detail.money("Leverage"), fin["leverage"]),
            ("Purchase price", detail.to_decimal(detail.values("Purchase price")[0]), fin["purchasePrice"]),
            ("Improvements", detail.money("Improvements"), fin["improvements"]),
            ("Closing, offering & holding costs", detail.money("Closing, offering & holding costs"), fin["cohCosts"]),
            ("Realbricks sourcing fee", detail.money("Realbricks sourcing fee"), fin["sourcingFees"]),
            ("Total property cost", detail.money("Total property cost"), fin["totalCost"]),
        ):
            if abs(D(shown) - D(str(stored))) > D("0.01"):
                bad.append(f"{label}: page {shown}, DB {stored}")
        assert not bad, "; ".join(bad)
