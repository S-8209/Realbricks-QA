"""
EntitySignUp - Page Object for Entity/Trust Signup and Onboarding
"""

import logging
import re
from typing import Optional
from playwright.sync_api import Error as PlaywrightError, Page
from realbricks.Configs.constants import UPLOAD_ID
from realbricks.Page.sign_up import SignUp

logger = logging.getLogger(__name__)


class EntitySignUp(SignUp):
    """Page object for Entity/Trust user signup and onboarding flow."""

    def __init__(self, page: Page, user: Optional[dict] = None) -> None:
        super().__init__(page, user)
        
        # ====================================================================
        # Entity-Specific Locators (in addition to inherited from SignUp)
        # ====================================================================
        
        # Account type selection
        self.loc_entity_trust_button = page.get_by_role("button", name="Entity/Trust")
        self.loc_individual_button = page.get_by_role("button", name="Individual")
        
        # Entity details locators
        self.loc_entity_name = page.get_by_role("textbox", name="Entity Name")
        self.loc_entity_type_dropdown = page.locator("#entityType").locator(
            "xpath=ancestor::div[contains(@class,'ant-select-selector')]"
        )
        self.loc_state_of_incorporation = page.get_by_role("textbox", name="State of Incorporation")
        
        # Entity address locators
        self.loc_residential_address = page.get_by_role("textbox", name="Residential address")
        self.loc_city = page.get_by_role("textbox", name="City")
        self.loc_state_dropdown = page.locator(".ant-select-selector").first
        self.loc_zip_code = page.get_by_role("textbox", name="Zip code")
        
        self.loc_entity_address = page.get_by_role("textbox", name="Entity address")
        self.loc_entity_city = page.get_by_role("textbox", name="Entity city")
        self.loc_entity_state_dropdown = page.locator(".ant-select-selector").nth(1)
        self.loc_entity_zip_code = page.get_by_role("textbox", name="Entity zip code")
        
        self.loc_same_as_residential_checkbox = page.get_by_role(
            "checkbox", name="My entity address is the same"
        )
        
        # KYC locators
        self.loc_ssn = page.get_by_role("textbox", name="Social security number")
        self.loc_ein = page.get_by_role("textbox", name="Employer Identification")
        self.loc_month = page.get_by_role("textbox", name="Month")
        self.loc_day = page.get_by_role("textbox", name="Day")
        self.loc_year = page.get_by_role("textbox", name="Year")
        
        # Entity document upload
        self.loc_entity_doc_type_dropdown = page.locator("#entity-doc-type-anchor")
        
        # Investment and Dwolla
        self.loc_preferred_state_dropdown = page.locator("#preferredState1")
        self.loc_investment_checkbox = page.get_by_role("checkbox", name="I agree to not invest")
        self.loc_dwolla_privacy_checkbox = page.locator(
            "div").filter(has_text="I have read and agree to Dwolla"
        ).get_by_label("")
        self.loc_dwolla_terms_checkbox = page.get_by_label("").nth(1)
        self.loc_confirm_link = page.get_by_role("link", name="Confirm")
        
        # Bank linking
        self.loc_connect_bank_button = page.get_by_role("button", name="Connect bank")
        self.loc_plaid_iframe = page.locator('iframe[title="Plaid Link"]')

    # ========================================================================
    # Account Type Selection
    # ========================================================================

    def select_entity_account_type(self) -> None:
        """Select Entity/Trust account type."""
        self.safe_click(self.loc_entity_trust_button, "Entity/Trust account type")
        logger.info("Entity/Trust account type selected")

    def select_individual_account_type(self) -> None:
        """Toggle back to Individual account type."""
        self.safe_click(self.loc_individual_button, "Individual account type")
        logger.info("Individual account type selected")

    def is_entity_fields_visible(self) -> bool:
        """Check if entity fields are visible."""
        is_visible = self.loc_entity_name.is_visible()
        logger.info(f"Entity fields visible: {is_visible}")
        return is_visible

    # ========================================================================
    # Step 1: Entity Details
    # ========================================================================

    def select_entity_type(self, entity_type: str) -> None:
        """Select entity type from dropdown."""
        self.safe_click(self.loc_entity_type_dropdown, "Entity Type dropdown trigger")
        self.safe_click(
            self.page.get_by_title(entity_type, exact=True).locator("div"),
            f"entity_type: {entity_type}"
        )
        logger.info(f"Entity type selected: {entity_type}")

    def entity_details(self, select_type: bool = True, check_terms: bool = True) -> None:
        """
        Fill entity details (Legal Name, Entity Name, Entity Type, State of Incorporation).
        
        Args:
            select_type: If False, skip entity type selection (for negative tests)
            check_terms: If False, don't check terms checkbox (for negative tests)
        """
        self.u = self.user
        
        self.safe_fill(self.loc_first_name, self.u["first_name"], "first_name")
        self.safe_fill(self.loc_last_name, self.u["last_name"], "last_name")
        self.safe_fill(self.loc_entity_name, self.u["entity_name"], "entity_name")
        
        if select_type:
            self.select_entity_type(self.u.get("entity_type", "Revocable Trust"))
        
        self.safe_fill(
            self.loc_state_of_incorporation,
            self.u["state_of_incorporation"],
            "state_of_incorporation"
        )
        self.safe_fill(self.loc_phone, self.u["number"], "phone")
        self.safe_fill(self.loc_email, self.u["email"], "email")
        self.safe_fill(self.loc_password, self.u["password"], "password")
        
        if check_terms:
            self.loc_checkbox_terms.check()
        
        logger.info(f"Entity details filled: {self.u['entity_name']}")

    def _answer_us_person_if_asked(self) -> None:
        """Some accounts get a US-person question before the address form."""
        question = self.np.get_by_role("radio", name="Yes")
        question.or_(self.np.locator("#address")).first.wait_for()
        if question.is_visible():
            question.check()
            self.click_continue(self.np)
            logger.info("US person question answered")

    # ========================================================================
    # Step 3: Entity Address (Residential + Entity Address)
    # ========================================================================

    def entity_address(self) -> None:
        """
        Fill residential address and entity address (optional same-as-residential checkbox).
        """
        if not self.np:
            self.np = self.page
        
        self.u = self.user
        
        self._answer_us_person_if_asked()

        self.safe_fill(self.np.locator("#address"), self.u["residential_address"], "residential_address")
        self.safe_fill(self.np.locator("#city"), self.u["city"], "city")
        self.select_dropdown_option_on(
            self.np,
            trigger_locator=self.np.locator(".ant-select-selector").first,
            option_text=self.u.get("state", "Georgia"),
        )
        self.safe_fill(self.np.locator("#zipCode"), self.u["zip"], "zip")
        self.np.locator("#zipCode").press("Tab")

        if self.u.get("same_as_residential", True):
            self.np.get_by_role("checkbox", name="My entity address is the same").check()
            logger.info("Entity address: same as residential")
        else:
            self.safe_fill(self.np.locator("#entityAddress"), 
                          self.u["entity_address"], "entity_address")
            self.safe_fill(self.np.locator("#entityCity"), 
                          self.u["entity_city"], "entity_city")
            self.select_dropdown_option_on(
                self.np,
                trigger_locator=self.np.locator(".ant-select-selector").nth(1),
                option_text=self.u["entity_state"],
            )
            self.safe_fill(self.np.locator("#entityZipCode"), 
                          self.u["entity_zip"], "entity_zip")
            logger.info("Entity address: different from residential")
        
        self.click_continue(self.np)
        logger.info("Address step completed")

    # ========================================================================
    # Step 4: KYC Details (SSN, EIN, DOB)
    # ========================================================================

    def entity_kyc(self) -> None:
        """Fill KYC details: SSN, EIN (optional), Date of Birth."""
        if not self.np:
            self.np = self.page
        
        self.u = self.user
        
        self.safe_fill(self.np.get_by_role("textbox", name="Social security number"), 
                      self.u["ssn"], "ssn")
        
        if self.u.get("ein"):
            self.safe_fill(self.np.get_by_role("textbox", name="Employer Identification"), 
                          self.u["ein"], "ein")
            logger.info("EIN filled")
        
        self.safe_fill(self.np.get_by_role("textbox", name="Month"), 
                      self.u["month"], "month")
        self.safe_fill(self.np.get_by_role("textbox", name="Day"), 
                      self.u["day"], "day")
        self.safe_fill(self.np.get_by_role("textbox", name="Year"), 
                      self.u["year"], "year")
        self.click_continue(self.np)
        logger.info("KYC details completed")

    # ========================================================================
    # Step 2: Entity Documentation Upload (comes straight after the PIN)
    # ========================================================================

    def entity_kyb_upload(self) -> None:
        """Upload entity KYB document (Articles of Incorporation, etc.)."""
        if not self.np:
            self.np = self.page
        
        self.u = self.user
        doc_type = self.u.get("entity_doc_type", "Articles of Incorporation")
        doc_path = self.u.get("entity_doc_path", UPLOAD_ID)

        selector = self.np.locator(".ant-select-selector").first
        selector.wait_for()
        if doc_type not in selector.inner_text():
            self.safe_click(selector, "Entity doc type dropdown")
            self.safe_click(self.np.get_by_title(doc_type, exact=True), f"Document type: {doc_type}")
        self.np.locator('input[type="file"]').set_input_files(doc_path)
        self.click_continue(self.np)
        # The upload to storage sometimes sits at 0% for a while on staging
        self.np.get_by_role("radio", name="Yes").or_(self.np.locator("#address")).first.wait_for(timeout=120_000)
        logger.info(f"Entity document uploaded: {doc_type} from {doc_path}")

    # ========================================================================
    # Step 5: Investment Range and Dwolla Terms
    # ========================================================================

    def entity_investment_and_dwolla(self) -> None:
        """Same page as for individuals: investment range, income, net worth, preferred state, then Dwolla terms."""
        if not self.np:
            self.np = self.page

        self.u = self.user
        self.Investment_range()

    # ========================================================================
    # Step 6: Bank Linking (Plaid)
    # ========================================================================

    def link_bank(self) -> None:
        """Link a sandbox bank through Plaid. A failed first attempt is retried once on the same account."""
        if not self.np:
            self.np = self.page

        # The app moves here itself once the Dwolla terms are saved; navigating early can cut that save off
        self.np.wait_for_url(re.compile(r"/sign-up/linkbank"), timeout=60_000)
        bank_page = self.np.url
        try:
            self._link_bank_once()
        except PlaywrightError as error:
            logger.warning(f"Bank linking failed, retrying on the same account: {str(error).splitlines()[0]}")
            for popup in [p for p in self.np.context.pages if p != self.np]:
                popup.close()
            self.np.goto(bank_page)
            self._link_bank_once()

    def _link_bank_once(self) -> None:
        self.np.wait_for_load_state("networkidle")   # an earlier click is ignored while the page is still loading
        # A success notification from the previous step can cover the button
        for close in self.np.locator(".ant-notification-notice-close").all():
            close.click()
        self.np.locator(".ant-notification-notice").first.wait_for(state="hidden")
        self.safe_click(self.np.get_by_role("button", name="Connect bank"), "Connect bank button")
        # Realbricks shows its own "uses Plaid to link your bank" dialog before Plaid opens
        # The dialog re-renders while Plaid loads behind it, so wait for Plaid's (still hidden) frame first
        self.np.locator('iframe[title="Plaid Link"]').wait_for(state="attached", timeout=60_000)
        self.safe_click(self.np.locator("button.bank-btn"), "Plaid introduction Continue")
        
        plaid = self.np.locator('iframe[title="Plaid Link"]').content_frame
        # Plaid renders slowly, and skips the phone screen on some retries
        plaid.get_by_role("button").first.wait_for(timeout=90_000)
        skip_phone = plaid.get_by_role("button", name="Continue without phone number")
        skip_phone.or_(plaid.get_by_role("button", name="Chase")).first.wait_for(timeout=90_000)
        if skip_phone.is_visible():
            self.safe_click(skip_phone, "Skip phone verification")
            self.safe_click(plaid.get_by_role("button", name="Continue", exact=True), "Plaid Continue")
        self.safe_click(plaid.get_by_role("button", name="Chase"), "Select Chase bank")

        with self.np.context.expect_page() as popup:
            self.safe_click(plaid.get_by_role("button", name="Continue to login"), "Continue to bank login")

        bank = popup.value
        self.safe_click(bank.get_by_role("button", name="Sign in"), "Bank Sign in")
        self.safe_click(bank.get_by_role("button", name="Get code"), "Bank Get code")
        self.safe_click(bank.get_by_role("button", name="Submit"), "Bank Submit code")
        self.safe_click(bank.locator("label").filter(has_text="Plaid Checking"), "Select Plaid Checking")
        self.safe_click(bank.get_by_role("button", name="Continue"), "Bank Continue")
        terms = bank.get_by_text("I have read and accept the")
        connect = bank.get_by_role("button", name="Connect account information")
        connect.wait_for()
        if terms.is_visible():
            terms.click()
        self.safe_click(connect, "Connect account information")
        if not bank.is_closed():
            bank.wait_for_event("close", timeout=60_000)

        self.safe_click(
            plaid.get_by_role("button", name="Finish without saving"),
            "Finish Plaid without saving"
        )
        self.np.get_by_text("Bank added successfully").wait_for(timeout=60_000)
        logger.info("Bank account linked successfully")
