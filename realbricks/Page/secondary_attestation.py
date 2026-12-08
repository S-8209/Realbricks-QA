"""Secondary Market access flow (RDS-1096, web): Unlock modal -> ID upload -> attestation details -> trading agreement."""
import logging
import re
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import BASE_URL, TIMEOUT_MEDIUM, UPLOAD_ID
from realbricks.Page.secondary_market_flow import S_buy_flow

logger = logging.getLogger(__name__)

EMPLOYMENT = ["Employed", "Unemployed", "Student", "Retired"]
OBJECTIVES = ["Capital preservation (Conservative)", "Capital preservation and growth (Moderate)", "Growth (Aggressive)"]
DETAILS_TITLE = "Tell us a bit more about you"
AGREEMENT_TITLE = "SECONDARY MARKET TRADING AGREEMENT"


class SecondaryAttestation:
    def __init__(self, page: Page, property_name: str = "Woodside"):
        self.page = page
        self.property_name = property_name
        self.unlock_title = page.get_by_text("Unlock Your Trading Access")
        self.start_button = page.get_by_role("button", name="Start Application")
        self.remind_button = page.get_by_role("button", name="Remind me later")
        self.id_title = page.get_by_text("ID Upload Required")
        self.details_title = page.get_by_text(DETAILS_TITLE)
        self.continue_button = page.get_by_role("button", name="Continue")
        self.agree_button = page.get_by_role("button", name="Agree to terms")
        self.agreement_title = page.get_by_text(AGREEMENT_TITLE, exact=True)
        self.employer = page.locator("#employerName")
        self.occupation = page.locator("#occupation")
        self.modal_close = page.locator(".ant-modal-close")

    # ── entry ──
    # Intended order: a user with no ID sees ID upload first, then the Unlock modal;
    # a user whose ID is on file sees the Unlock modal. Start Application then opens the details, then the agreement.
    def open_buy(self) -> None:
        """Click Buy now on the property card and enter the PIN; waits for the first application screen."""
        self.page.wait_for_url(lambda url: "/login" not in url, timeout=TIMEOUT_MEDIUM * 2)
        self.page.goto(BASE_URL, wait_until="domcontentloaded")
        S_buy_flow(self.page, self.property_name).open_buy_form()
        self.id_title.or_(self.unlock_title.first).first.wait_for(timeout=TIMEOUT_MEDIUM)

    def open_unlock_modal(self) -> None:
        """For a user whose ID is on file: Buy now opens the Unlock modal."""
        self.open_buy()
        self.unlock_title.first.wait_for(timeout=TIMEOUT_MEDIUM)

    def start_application(self) -> None:
        self.start_button.click()
        self.id_title.or_(self.details_title).or_(self.agreement_title).first.wait_for(timeout=TIMEOUT_MEDIUM)

    def upload_id_if_asked(self) -> bool:
        """Upload a passport if the ID screen is showing; waits for whichever screen comes next."""
        if not self.id_title.is_visible():
            return False
        self.page.locator("div.ant-select-in-form-item").click()
        self.page.locator(".ant-select-item-option", has_text="Passport").first.click()
        self.page.locator('input[type="file"]').set_input_files(UPLOAD_ID)
        expect(self.continue_button).to_be_enabled(timeout=TIMEOUT_MEDIUM)
        self.continue_button.click()
        expect(self.id_title).not_to_be_visible(timeout=TIMEOUT_MEDIUM)
        self.unlock_title.first.or_(self.details_title).or_(self.agreement_title).first.wait_for(timeout=TIMEOUT_MEDIUM)
        return True

    def open_details(self) -> None:
        """Get to the details screen whichever order the app shows the ID upload and the Unlock modal in."""
        self.open_buy()
        self.upload_id_if_asked()
        if self.unlock_title.first.is_visible():
            self.start_application()
        self.upload_id_if_asked()
        expect(self.details_title).to_be_visible()

    # ── details form ──
    def radio(self, label: str):
        return self.page.get_by_role("radio", name=label, exact=True)

    def labels(self, names) -> list:
        return [n for n in names if self.page.get_by_text(n, exact=True).count()]

    def fill_required(self, status="Employed", broker="No", objective=OBJECTIVES[1]) -> None:
        self.page.get_by_text(status, exact=True).click()
        self.page.locator(".ant-modal-body").last.get_by_text(broker, exact=True).click()
        self.page.get_by_text(objective, exact=True).click()

    def details_text(self) -> str:
        return self.page.locator(".ant-modal-body").last.inner_text()
