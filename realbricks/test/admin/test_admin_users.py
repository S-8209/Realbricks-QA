"""Admin UI -> Users -> User Management. Read-only: it lists, searches and compares to the DB; it freezes, approves or
edits nothing."""
import re
import pytest
from decimal import Decimal as D
from realbricks.DB.db_connector import DBConnector
from realbricks.Page.admin_users_page import AdminUsersPage, COLUMNS, TABS
from realbricks.test_data.secondary_trade_data import TRADER_A, TRADER_B
from realbricks.Utils.secondary_helpers import admin_ui_login


@pytest.fixture(scope="module")
def admin_context(browser):
    db = DBConnector()
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    admin_ui_login(ctx, db)
    db.close()
    yield ctx
    ctx.close()


@pytest.fixture
def users(admin_context):
    page = admin_context.new_page()
    u = AdminUsersPage(page)
    u.open()
    yield u
    page.close()


class TestUserListLayout:
    def test_columns(self, users):
        assert users.headers() == COLUMNS

    def test_default_page_shows_ten_rows(self, users):
        assert users.rows.count() == 10

    @pytest.mark.parametrize("tab", TABS)
    def test_each_tab_loads(self, admin_context, tab):
        page = admin_context.new_page()
        u = AdminUsersPage(page)
        u.open(tab)
        assert u.headers(), f"{tab}: no table headers"
        page.close()

    @pytest.mark.parametrize("size", ["5", "15", "25"])
    def test_page_size(self, users, size):
        users.page_size.click()
        users.page.get_by_role("option", name=size, exact=True).click()
        users.page.wait_for_timeout(3000)
        users.settle()
        assert users.rows.count() == int(size)

    def test_newest_users_first(self, users):
        """Default sort is id descending: registration dates never increase down the list."""
        dates = [re.search(r"\d{2}/\d{2}/\d{4}", r.inner_text()).group(0) for r in users.rows.all()]
        from datetime import datetime
        parsed = [datetime.strptime(d, "%m/%d/%Y") for d in dates]
        assert parsed == sorted(parsed, reverse=True)


class TestUserSearch:
    def test_search_by_email_finds_only_that_user(self, users):
        users.search(TRADER_A["email"])
        assert users.emails() == [TRADER_A["email"]]

    def test_search_is_not_case_sensitive(self, users):
        users.search(TRADER_B["email"].upper())
        assert TRADER_B["email"] in users.emails()

    def test_search_with_no_match_shows_nothing(self, users):
        users.search("no-such-user-zzzzzz@example.invalid")
        assert users.emails() == []

    def test_clearing_search_restores_the_list(self, users):
        users.search(TRADER_A["email"])
        users.search("")
        assert users.rows.count() == 10


class TestUserRowMatchesDb:
    @pytest.mark.parametrize("trader", [TRADER_A, TRADER_B], ids=["trader_a", "trader_b"])
    def test_row_matches_database(self, users, trader, db_client):
        uid = int(trader["user_id"])
        users.search(trader["email"])
        row = users.row_for(trader["email"])
        holdings = db_client.fetch_all(
            'SELECT "totalInvestmentAmount" FROM public."UserPropertyHoldings" WHERE "userId"=%s AND "deletedAt" IS NULL AND "noOfShares" > 0', (uid,))
        user = db_client.fetch_one('SELECT "createdAt" FROM public."User" WHERE id=%s', (uid,))
        bad = []
        if int(row["PROPERTIES INVESTED"]) != len(holdings):
            bad.append(f"properties invested: admin {row['PROPERTIES INVESTED']}, DB {len(holdings)}")
        invested = sum(D(h["totalInvestmentAmount"]) for h in holdings)
        if abs(users.money(row["TOTAL VALUE"]) - invested) > D("0.01"):
            bad.append(f"total value: admin {row['TOTAL VALUE']}, DB holdings cost {invested:.2f}")
        if row["INVESTMENT STATUS"] != ("Invested" if holdings else "Not Invested"):
            bad.append(f"investment status: {row['INVESTMENT STATUS']}")
        if row["REGISTERED ON"] != user["createdAt"].strftime("%m/%d/%Y"):
            bad.append(f"registered on: admin {row['REGISTERED ON']}, DB {user['createdAt']:%m/%d/%Y}")
        assert not bad, "; ".join(bad)


FILTER_EXPECTED = {   # filter -> {option: text the matching column shows}
    "KYC APPROVED": {"Yes": "Yes", "No": "No"},
    "INVESTMENT STATUS": {"Invested": "Invested", "Not Invested": "Not Invested"},
    "REGULATION D STATUS": {"Approved": "Approved", "Not Approved": "Not Approved", "Pending": "Pending", "Not Requested": "Not Requested"},
    "ACCOUNT TYPE": {"Individual": "INDIVIDUAL", "Entity": "ENTITY"},
}


class TestUserFilters:
    @pytest.mark.parametrize("name", list(FILTER_EXPECTED))
    def test_filter_offers_the_expected_options(self, users, name):
        assert users.filter_options(name) == list(FILTER_EXPECTED[name])

    @pytest.mark.parametrize("name,option", [(n, o) for n, opts in FILTER_EXPECTED.items() for o in opts])
    def test_filter_only_returns_matching_users(self, users, name, option):
        users.choose_filter(name, option)
        values = users.column(name)
        expected = FILTER_EXPECTED[name][option]
        assert all(v.upper() == expected.upper() for v in values), f"{name}={option}: rows show {sorted(set(values))}"

    def test_two_filters_combine(self, users):
        users.choose_filter("ACCOUNT TYPE", "Entity")
        users.choose_filter("INVESTMENT STATUS", "Not Invested")
        kinds, status = users.column("ACCOUNT TYPE"), users.column("INVESTMENT STATUS")
        assert kinds and all(k.upper() == "ENTITY" for k in kinds)
        assert all(s == "Not Invested" for s in status)


class TestUserSorting:
    def test_email_sorts_ascending_then_descending(self, users):
        # The server orders by the database's language rules, which ignore '@' and '.', so compare the same way
        def key(email):
            return re.sub(r"[^a-z0-9]", "", email.lower())

        users.sort_by("EMAIL")
        first = [key(e) for e in users.emails()]
        users.sort_by("EMAIL")
        second = [key(e) for e in users.emails()]
        assert sorted(first) == first or sorted(first, reverse=True) == first, f"first click not sorted: {first}"
        assert first != second and (sorted(second) == second or sorted(second, reverse=True) == second), "second click did not reverse the order"
