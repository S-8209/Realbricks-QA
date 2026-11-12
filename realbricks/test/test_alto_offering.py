"""RDS-861: Create Offering in Alto (staging only, Alto sandbox). The tests here that only LOOK at the form change nothing;
tests that save a property are marked 'mutating' because every property and offering they create stays on staging."""
import pytest
from playwright.sync_api import expect
from realbricks.DB.db_connector import DBConnector
from realbricks.Page.admin_property_page import AdminPropertyPage
from realbricks.test.test_secondary_fee_race_admin_ui import _login


@pytest.fixture(scope="module")
def super_admin_context(browser):
    db = DBConnector()
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    _login(ctx, db)   # sagar10@yopmail.com is a Super Admin
    db.close()
    yield ctx
    ctx.close()


@pytest.fixture
def add_property(super_admin_context):
    page = super_admin_context.new_page()
    form = AdminPropertyPage(page)
    form.open_add_property()
    yield form
    page.close()


class TestPermissions:
    def test_co01_super_admin_sees_the_alto_checkbox(self, add_property):
        expect(add_property.alto_section).to_be_visible()
        expect(add_property.alto_label).to_be_visible()
        expect(add_property.alto_checkbox).to_have_count(1)
        expect(add_property.alto_checkbox).to_be_enabled()

    def test_co01_checkbox_is_optional_and_starts_unselected(self, add_property):
        """R-03: not every property is eligible for IRA investment, so it must not be preselected."""
        expect(add_property.alto_checkbox).not_to_be_checked()
        add_property.alto_checkbox.check()
        expect(add_property.alto_checkbox).to_be_checked()
        add_property.alto_checkbox.uncheck()
        expect(add_property.alto_checkbox).not_to_be_checked()
