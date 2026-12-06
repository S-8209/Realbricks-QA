import re
import logging
import requests
from typing import Optional

from playwright.sync_api import Page
from realbricks.Page.base_page import BasePage

from realbricks.Configs.constants import (
    SIGN_UP_URL,
    LOGIN_URL,
    YOPMAIL_URL,
    API_BASE_URL,
    DEFAULT_PIN,
    TIMEOUT_SHORT,
    TIMEOUT_MEDIUM,
    TIMEOUT_LONG,
    ONBOARDING_SUCCESS_URL,
    UPLOAD_ID
)

logger = logging.getLogger(__name__)


class SignUp(BasePage):
    """Page object for sign-up and onboarding flows."""

    def __init__(self, page: Page, user: Optional[dict] = None) -> None:
        super().__init__(page)
        self.user = user

        # Sign-up form locators
        self.loc_first_name     = page.get_by_role("textbox",  name="Legal First Name")
        self.loc_last_name      = page.get_by_role("textbox",  name="Legal Last Name")
        self.loc_email          = page.get_by_role("textbox",  name="Email")
        self.loc_phone          = page.get_by_role("textbox",  name="Phone Number")
        self.loc_password       = page.get_by_role("textbox",  name="Password")
        self.loc_checkbox_terms = page.get_by_role("checkbox", name="I have read and agree to the")
        self.loc_checkbox_ref   = page.get_by_role("checkbox", name="By checking this box, I")
        self.loc_button_sign_up = page.get_by_role("button",   name="Sign Up")
        self.loc_referral       = page.locator("#signup-form_referredBy")
        self.loc_notification   = page.locator(".ant-notification-notice, .ant-message-notice")
        self.loc_fw600          = page.locator("[class='fw-600']")

        # Validation messages
        self.loc_duplicate_email          = page.locator(".ant-notification-notice-description", has_text="Email is already registered")
        self.loc_invalid_email_message    = page.get_by_text("Enter a valid email address.")
        self.loc_invalid_password_message = page.get_by_text("Ensure your password is between 8 and 20 characters long, incorporating a mix of lowercase letters (a-z), uppercase letters (A-Z), numbers (0-9), and special characters (e.g., !#$%&()*+,-./:;<=>?@[]^`{|}~) for enhanced security.")
        self.loc_pin_setup_mismatch       = page.get_by_text("PIN does not match.")

        # Yopmail locators
        self.loc_yopmail_input = page.locator("//input[@id='login']")
        self.loc_yopmail_inbox = page.get_by_title("Check Inbox @yopmail.com")
        self.loc_ifmail_frame  = page.frame_locator("#ifmail")

    def sign_up(self) -> tuple:
        """Fill sign-up form. Returns (email, page)."""
        self.u = self.user
        self.safe_fill(self.loc_first_name, self.u["first_name"], "first_name")
        self.safe_fill(self.loc_last_name,  self.u["last_name"],  "last_name")
        self.safe_fill(self.loc_email,      self.u["email"],      "email")
        self.safe_fill(self.loc_phone,      self.u["number"],     "phone")
        self.safe_fill(self.loc_password,   self.u["password"],   "password")
        self.loc_checkbox_terms.check()
        logger.info("Checked terms checkbox")
        # The SMS consent box stays disabled until the phone number is valid
        if self.loc_checkbox_ref.is_enabled():
            self.loc_checkbox_ref.check()
            logger.info("Checked marketing checkbox")
        logger.info(f"Sign-up form filled: {self.u['email']}")
        return self.u["email"], self.page

    def enter_referral_code(self, code: str, leave_field: bool = True) -> None:
        """Type a referral code the way a user does (key by key), then move to another field so any on-blur check runs."""
        self.loc_referral.click()
        self.loc_referral.fill("")
        self.loc_referral.press_sequentially(code, delay=50)
        if leave_field:
            self.loc_password.click()
            self.page.wait_for_timeout(1500)
        logger.info(f"Referral code entered: {code!r}")

    def referral_messages(self) -> list:
        """Inline messages (error or warning) shown on the Referral Code field."""
        item = self.page.locator(".ant-form-item").filter(has=self.loc_referral)
        return [m.strip() for m in item.locator(".ant-form-item-explain").all_inner_texts() if m.strip()]

    def submit_sign_up(self, wait_for_confirmation: bool = True) -> None:
        """Click Sign Up button and wait for confirmation."""
        self.safe_click(self.loc_button_sign_up, "Sign Up button")
        if wait_for_confirmation:
            self.loc_fw600.wait_for(state="visible")
        logger.info(f"Sign-up submitted: {self.u['email']}")

    def resend_email_verification(self) -> str:
        """Capture verification email text and click resend."""
        v_email = self.loc_fw600.text_content()
        self.safe_click(
            self.page.get_by_role("button", name="Resend email"), "Resend email"
        )
        logger.info("Resend email clicked")
        return v_email

    def email_verification(self) -> Page:
        """Verify the email through the API instead of the yopmail inbox (which shows a bot check), then log in,
        which routes a user without a PIN to PIN setup. The page used for sign-up becomes self.np."""
        logger.info("Verifying email through the API")
        self.page.goto(LOGIN_URL, wait_until="domcontentloaded")
        self.page.locator("#email").fill(self.u["email"])
        self.page.locator("#password").fill(self.u["password"])
        with self.page.expect_response(lambda r: "/api/v1/login" in r.url and r.request.method == "POST") as info:
            self.page.get_by_role("button", name="Log in").click()
        assert info.value.ok, f"Login failed for {self.u['email']}: {info.value.status}"
        token = info.value.json()["data"]["accessToken"]
        verify = requests.get(
            f"{API_BASE_URL}/api/v1/user/verify-email", params={"token": token}, allow_redirects=False, timeout=60
        )   # plain requests: Playwright's request client hangs on this call with a valid token
        assert verify.status_code == 302, f"verify-email gave {verify.status_code}: {verify.text[:200]}"
        self.page.goto(LOGIN_URL, wait_until="domcontentloaded")
        self.page.locator("#email").fill(self.u["email"])
        self.page.locator("#password").fill(self.u["password"])
        self.page.get_by_role("button", name="Log in").click()
        self.page.wait_for_url(re.compile(r"/sign-up/createpin"), timeout=TIMEOUT_LONG)
        self.np = self.page
        logger.info("Email verified, on PIN setup")
        return self.np

    def pin_setup(self) -> None:
        """Set and confirm PIN on new tab."""
        self.fill_pin(self.np, self.u["pin"])
        self.safe_click(self.np.get_by_text("Save PIN"), "Save PIN")
        self.fill_pin(self.np, self.u["confirm_pin"])
        self.safe_click(self.np.get_by_text("Confirm"), "Confirm PIN")
        logger.info("PIN set and confirmed")

    def user_onboarding(self) -> None:
        """Complete US person, address, SSN/DOB steps on new tab."""
        self.np.get_by_role("radio", name="Yes").check()
        self.click_continue(self.np)
        logger.info("US person question answered")

        self.np.get_by_role("textbox", name="Residential address").fill(self.u["residential_address"])
        self.np.get_by_role("textbox", name="City").fill(self.u["city"])
        self.select_dropdown_option_on(
            self.np,
            trigger_locator=self.np.locator(".ant-select-selector"),
            option_text=self.u.get("state", "Georgia"),
        )
        self.np.get_by_role("textbox", name="Zip code").fill(self.u["zip"])
        self.np.get_by_role("textbox", name="Zip code").press("Tab")
        self.click_continue(self.np)
        logger.info("Address step completed")

        self.np.get_by_role("textbox", name="Social security number").fill(self.u["ssn"])
        self.np.get_by_role("textbox", name="Month").fill(self.u["month"])
        self.np.get_by_role("textbox", name="Day").fill(self.u["day"])
        self.np.get_by_role("textbox", name="Year").fill(self.u["year"])
        self.click_continue(self.np)
        logger.info("SSN and DOB step completed")

    def id_upload(self) -> None:
        """Upload government ID on new tab."""
        self.np.locator("div.ant-select-in-form-item").click()
        self.np.locator("#identification-anchor").get_by_text("Passport", exact=True).click()
        self.np.locator('input[type="file"]').set_input_files(UPLOAD_ID)
        self.click_continue(self.np)
        logger.info("ID uploaded successfully")

    def Investment_range(self) -> None:
        """Complete investment range and Dwolla terms steps on new tab."""
        self.np.locator("[class='ant-radio']").nth(1).check()
        # Both are required before Continue enables
        self.select_dropdown_option_on(
            self.np,
            trigger_locator=self.np.locator("#annualGrossIncome-select"),
            option_text=self.u.get("annual_income", "$100,001 - $200,000"),
        )
        self.select_dropdown_option_on(
            self.np,
            trigger_locator=self.np.locator("#totalNetWorth-select"),
            option_text=self.u.get("net_worth", "$150,001 - $500,000"),
        )
        self.select_dropdown_option_on(
            self.np,
            trigger_locator=self.np.locator("#preferredState1"),
            option_text=self.u.get("investment_state", "Alabama"),
        )
        self.np.get_by_role("checkbox", name="I agree to not invest more").check()
        self.click_continue(self.np)
        logger.info("Investment range step completed")

        self.np.locator("div").filter(
            has_text=re.compile(r"^I have read and agree to Dwolla's Privacy Policy and Terms and Conditions\.$")).get_by_label("").check()
        self.np.get_by_label("").nth(1).check()
        self.np.get_by_role("link", name="Confirm").click()
        logger.info("Dwolla terms accepted")

    def skip_add_bank(self) -> Page:
        """Skip add bank and navigate to home. Returns new tab page."""
        self.np.wait_for_url(ONBOARDING_SUCCESS_URL)
        self.np.locator("a").nth(1).click()
        self.np.wait_for_load_state("networkidle")
        self.np.locator("a.fw-600.back-link").click()
        logger.info("Onboarding complete — navigated to home")
        return self.np

    def add_bank_via_onbaording(self) -> None:
        """Click Connect bank during onboarding."""
        self.np.wait_for_url(ONBOARDING_SUCCESS_URL)
        self.np.locator("a").nth(1).click()
        self.np.wait_for_load_state("networkidle")
        self.np.get_by_role("button", name="Connect bank").click()
        logger.info("Connect bank clicked")


class EntitySignUp(SignUp):
    """Page object for Entity/Trust sign-up flow."""

    def __init__(self, page: Page, user: Optional[dict] = None, new_page: Page = None) -> None:
        super().__init__(page, user)
        self.active_page = new_page if new_page else page

    def select_entity_account_type(self) -> None:
        """Choose the Entity/Trust option on the signup form."""
        self.safe_click(self.page.get_by_role("button", name="Entity/Trust"), "Entity/Trust account type")

    def select_individual_account_type(self) -> None:
        """Toggle back to Individual account type."""
        self.safe_click(self.page.get_by_role("button", name="Individual"), "Individual account type")

    def is_entity_fields_visible(self) -> bool:
        """Check whether the entity-only fields are currently shown."""
        return self.page.get_by_role("textbox", name="Entity Name").is_visible()

    def select_entity_type(self, entity_type: str) -> None:
        """Open the Entity Type dropdown and select one of the 5 valid options."""
        self.page.locator("#entityType").locator(
            "xpath=ancestor::div[contains(@class,'ant-select-selector')]"
        ).click()
        self.safe_click(
            self.page.get_by_title(entity_type, exact=True).locator("div"),
            f"entity_type option: {entity_type}"
        )

    def entity_details(self, select_type: bool = True) -> None:
        """Fill entity name, type, and personal info fields. Does NOT submit.

        Args:
            select_type: set False to leave Entity Type unselected
                        (used for the "Entity Type required" negative test).
        """
        self.u = self.user

        self.safe_fill(self.page.get_by_role("textbox", name="Legal First Name"), self.u["first_name"], "first_name")
        self.safe_fill(self.page.get_by_role("textbox", name="Legal Last Name"), self.u["last_name"], "last_name")
        self.safe_fill(self.page.get_by_role("textbox", name="Entity Name"), self.u["entity_name"], "entity_name")

        if select_type:
            self.select_entity_type(self.u.get("entity_type", "Revocable Trust"))

        self.safe_fill(self.page.get_by_role("textbox", name="State of Incorporation"), self.u["state_of_incorporation"], "state_of_incorporation")
        self.safe_fill(self.page.get_by_role("textbox", name="Phone Number"), self.u["number"], "phone")
        self.safe_fill(self.page.get_by_role("textbox", name="Email"), self.u["email"], "email")
        self.safe_fill(self.page.get_by_role("textbox", name="Password"), self.u["password"], "password")
        self.page.get_by_role("checkbox", name="I have read and agree to the").check()
        logger.info(f"Entity details filled: {self.u['entity_name']}")

    # ── Onboarding (runs on self.np — the tab opened by email_verification) ──
    # NOTE: entity-only screens (entity address, EIN, KYB document) are built from
    # Entity_Sign_Up.py locators and not yet verified against staging.

    def entity_address(self) -> None:
        """Answer US person question, fill residential address and entity address."""
        question = self.np.get_by_role("radio", name="Yes")
        question.or_(self.np.locator("#address")).first.wait_for()
        if question.is_visible():
            question.check()
            self.click_continue(self.np)
            logger.info("US person question answered")

        self.np.locator("#address").fill(self.u["residential_address"])
        self.np.locator("#city").fill(self.u["city"])
        self.select_dropdown_option_on(
            self.np,
            trigger_locator=self.np.locator(".ant-select-selector").first,
            option_text=self.u.get("state", "Georgia"),
        )
        self.np.locator("#zipCode").fill(self.u["zip"])
        self.np.locator("#zipCode").press("Tab")

        if self.u.get("same_as_residential", True):
            self.np.get_by_role("checkbox", name="My entity address is the same").check()
            logger.info("Entity address set to same as residential")
        else:
            self.np.locator("#entityAddress").fill(self.u["entity_address"])
            self.np.locator("#entityCity").fill(self.u["entity_city"])
            self.select_dropdown_option_on(
                self.np,
                trigger_locator=self.np.locator(".ant-select-selector").nth(1),
                option_text=self.u["entity_state"],
            )
            self.np.locator("#entityZipCode").fill(self.u["entity_zip"])
            logger.info("Entity address filled")
        self.click_continue(self.np)
        logger.info("Address step completed")

    def entity_kyc(self) -> None:
        """Fill SSN, EIN (optional) and DOB."""
        self.np.get_by_role("textbox", name="Social security number").fill(self.u["ssn"])
        if self.u.get("ein"):
            self.np.get_by_role("textbox", name="Employer Identification").fill(self.u["ein"])
            logger.info("EIN filled")
        self.np.get_by_role("textbox", name="Month").fill(self.u["month"])
        self.np.get_by_role("textbox", name="Day").fill(self.u["day"])
        self.np.get_by_role("textbox", name="Year").fill(self.u["year"])
        self.click_continue(self.np)
        logger.info("SSN, EIN and DOB step completed")

    def entity_kyb_upload(self) -> None:
        """Select entity document type and upload the business KYB document."""
        doc_type = self.u.get("entity_doc_type", "Articles of Incorporation")
        selector = self.np.locator(".ant-select-selector").first
        selector.wait_for()
        if doc_type not in selector.inner_text():
            self.safe_click(selector, "Entity doc type dropdown")
            self.safe_click(self.np.get_by_title(doc_type, exact=True), f"Document type: {doc_type}")
        self.np.locator('input[type="file"]').set_input_files(self.u.get("entity_doc_path", UPLOAD_ID))
        self.click_continue(self.np)
        logger.info(f"Entity document uploaded: {doc_type}")