import logging
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import TIMEOUT_LONG
from realbricks.Page.admin_users_page import ADMIN_UI

logger = logging.getLogger(__name__)
assert ADMIN_UI == "https://staging-backendui.realbricks.com", "Alto offering tests are staging-only: each property/offering they create cannot be deleted"


class AdminPropertyPage:
    """Admin UI -> Property Management -> Add Property (staging-backendui.realbricks.com/properties/addProperty)."""

    def __init__(self, page: Page):
        self.page = page
        self.alto_section = page.get_by_text("Alto Offering", exact=True)
        self.alto_label = page.get_by_text("Create Offering in Alto", exact=True)
        self.alto_checkbox = page.locator("label").filter(has_text="Create Offering in Alto").locator("input[type=checkbox]")
        self.save_as_draft = page.get_by_role("button", name="SAVE AS DRAFT")
        self.publish = page.get_by_role("button", name="PUBLISH")

    def open_add_property(self) -> None:
        self.page.goto(f"{ADMIN_UI}/properties/addProperty")
        expect(self.page.get_by_text("Basic Details", exact=True)).to_be_visible(timeout=TIMEOUT_LONG)
        self.page.wait_for_timeout(1500)
