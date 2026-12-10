"""
Entity Signup Validation Tests
Tests for entity user signup page validation
Imports EntitySignUp from entity_sign_up.py (not sign_up.py)
"""

import pytest
import logging
from playwright.sync_api import Page, expect
from realbricks.Page.Entity_Sign_Up import EntitySignUp
from realbricks.test_data.sign_up_data import (
    INVALID_SIGNUP_PASSWORDS,
    INVALID_SIGNUP_PHONES,
    User_with_existing_email,
)
from realbricks.Configs.constants import (
    VALID_ENTITY_TYPES,
    ENTITY_NAME_MAX_LENGTH,
    SUCCESS_SIGN_UP_URL,
    INITIAL_MARKETPLACE_URL,
    QA_USER,
)

logger = logging.getLogger(__name__)

# First sentence only: the page joins it to the "Consecutive ..." sentence without a space and repeats the message in
# several elements, so the full text never matched.
STATE_FORMAT_ERROR = "State of Incorporation may only include letters, spaces, hyphens (-), and apostrophes (')."
ENTITY_NAME_LEADING_SPACE_ERROR = "Entity name cannot start with a space."


class TestEntitySignUp:

    # ── Positive ──────────────────────────────────────────────────

    def test_entity_sign_up(self, sign_up_page: Page, entity_signup):
        """TC01 - Valid entity user can sign up successfully."""
        logger.info("TC01 - Valid entity sign up")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up()
        expect(sign.loc_fw600).to_be_visible()
        logger.info(f"TC01 - Entity signed up: {entity_signup['email']}")

    
    @pytest.mark.smoke
    def test_entity_sign_up_and_onboarding(self, sign_up_page: Page, entity_signup):
        """
        TC27 - Entity user completes full signup and onboarding flow end-to-end.
        
        Comprehensive test covering all 12 steps:
        1. Navigate to signup
        2. Select Entity/Trust account type
        3. Fill entity details
        4. Submit signup form
        5. Email verification
        6. PIN setup
        7. Entity documentation upload
        8. Entity address information
        9. KYC details (SSN, EIN, DOB)
        10. Investment range and Dwolla acceptance
        11. Bank account linking
        12. Marketplace access verification
        """
        logger.info("=" * 70)
        logger.info("TC27 - Starting comprehensive entity signup and onboarding flow")
        logger.info("=" * 70)
        
        # ── STEP 1-4: Signup ──
        logger.info("\n[Step 1-4/12] Entity signup form")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        assert sign.is_entity_fields_visible(), "Entity fields not visible"
        logger.info("✓ Entity/Trust account type selected")
        
        sign.entity_details()
        logger.info(f"✓ Entity details filled: {entity_signup['entity_name']}")
        
        sign.submit_sign_up()
        expect(sign_up_page).to_have_url(SUCCESS_SIGN_UP_URL)
        logger.info(f"✓ Signup submitted: {entity_signup['email']}")
        
        # ── STEP 5: Email verification ──
        logger.info("\n[Step 5/12] Email verification via yopmail")
        sign.email_verification()
        logger.info("✓ Email verified and activation link clicked")
        
        # ── STEP 6: PIN setup ──
        logger.info("\n[Step 6/12] PIN setup")
        sign.pin_setup()
        logger.info("✓ PIN created and confirmed")
        
        # ── STEP 7: Entity documentation ──
        logger.info("\n[Step 7/12] Entity documentation upload")
        sign.entity_kyb_upload()
        doc_type = entity_signup.get("entity_doc_type", "Articles of Incorporation")
        logger.info(f"✓ Document uploaded: {doc_type}")
        
        # ── STEP 8: Entity address ──
        logger.info("\n[Step 8/12] Entity address information")
        sign.entity_address()
        logger.info(f"✓ Address filled: {entity_signup['city']}, {entity_signup['state']}")
        
        # ── STEP 9: KYC details ──
        logger.info("\n[Step 9/12] KYC details (SSN, EIN, DOB)")
        sign.entity_kyc()
        logger.info("✓ KYC details completed (SSN, DOB, EIN if provided)")
        
        # ── STEP 10: Investment range and Dwolla ──
        logger.info("\n[Step 10/12] Investment range and Dwolla terms")
        sign.entity_investment_and_dwolla()
        logger.info("✓ Investment preferences and Dwolla terms accepted")
        
        # ── STEP 11: Bank linking ──
        logger.info("\n[Step 11/12] Bank account linking via Plaid")
        sign.link_bank()
        logger.info("✓ Bank account linked successfully")
        
        # ── STEP 12: Marketplace access ──
        logger.info("\n[Step 12/12] Verifying marketplace access")
        expect(sign.np).to_have_url(INITIAL_MARKETPLACE_URL)
        logger.info("✓ Marketplace dashboard reached")
        
        logger.info("=" * 70)
        logger.info("✅ TC27 - COMPREHENSIVE E2E TEST PASSED")
        logger.info(f"   Entity User: {entity_signup['email']}")
        logger.info(f"   Entity Name: {entity_signup['entity_name']}")
        logger.info(f"   Entity Type: {entity_signup['entity_type']}")
        logger.info(f"   State: {entity_signup['state_of_incorporation']}")
        logger.info("=" * 70)

    @pytest.mark.parametrize("entity_type", VALID_ENTITY_TYPES)
    def test_entity_type_options(self, sign_up_page: Page, entity_signup, entity_type):
        """TC02 - Each valid Entity Type option can be selected and submitted."""
        logger.info(f"TC02 - Testing entity type: {entity_type}")
        entity_signup["entity_type"] = entity_type
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up()
        logger.info(f"TC02 - Entity type '{entity_type}' accepted")

    def test_toggle_to_entity_shows_entity_fields(self, sign_up_page: Page, entity_signup):
        """TC03 - Selecting Entity/Trust shows the entity-only fields."""
        logger.info("TC03 - Verifying entity fields appear")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        assert sign.is_entity_fields_visible(), "Entity fields did not appear after selecting Entity/Trust"
        logger.info("TC03 - Entity fields visible")

    def test_toggle_back_to_individual_hides_entity_fields(self, sign_up_page: Page, entity_signup):
        """TC04 - Switching back to Individual hides the entity-only fields."""
        logger.info("TC04 - Verifying entity fields disappear on toggle back")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.select_individual_account_type()
        assert not sign.is_entity_fields_visible(), "Entity fields still visible after switching to Individual"
        logger.info("TC04 - Entity fields correctly hidden")

    def test_entity_name_numeric_only(self, sign_up_page: Page, entity_signup):
        """TC16 - Numeric-only Entity Name is valid per RDS-900 (numbers explicitly allowed)."""
        logger.info("TC16 - Testing numeric-only entity name")
        entity_signup["entity_name"] = "12345"
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up()
        logger.info("TC16 - Numeric entity name accepted, as confirmed by RDS-900")

    def test_entity_name_max_length_accepted(self, sign_up_page: Page, entity_signup):
        """TC13 - Entity Name at exactly 120 characters is accepted."""
        logger.info("TC13 - Testing entity name at max length (120 chars)")
        entity_signup["entity_name"] = "A" * ENTITY_NAME_MAX_LENGTH
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up()
        logger.info("TC13 - 120-character entity name accepted")

    def test_entity_name_single_character_accepted(self, sign_up_page: Page, entity_signup):
        """TC23 - Entity Name with a single character is accepted (confirmed not a defect)."""
        logger.info("TC23 - Testing single-character entity name")
        entity_signup["entity_name"] = "A"
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up()
        logger.info("TC23 - Single-character entity name accepted")

    # ── Negative ──────────────────────────────────────────────────

    def test_entity_existing_email(self, sign_up_page: Page, entity_signup):
        """TC05 - Entity signup with an existing email shows duplicate error."""
        logger.info("TC05 - Testing duplicate email for entity signup")
        entity_signup["email"] = User_with_existing_email["email"]
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up(wait_for_confirmation=False)
        expect(sign.loc_duplicate_email).to_be_visible()
        logger.info("TC05 - Duplicate email error shown")

    @pytest.mark.parametrize("password", INVALID_SIGNUP_PASSWORDS)
    def test_entity_invalid_password(self, sign_up_page: Page, entity_signup, password):
        """TC07 - Invalid password shows error on entity signup."""
        logger.info(f"TC07 - Testing invalid password: {password}")
        entity_signup["password"] = password
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_invalid_password_message).to_be_visible()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC07 - Password correctly rejected")

    @pytest.mark.parametrize("number", INVALID_SIGNUP_PHONES)
    def test_entity_invalid_phone(self, sign_up_page: Page, entity_signup, number):
        """TC08 - Invalid phone number disables Sign Up on entity signup."""
        logger.info(f"TC08 - Testing invalid phone: {number}")
        entity_signup["number"] = number
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC08 - Phone correctly rejected")

    def test_entity_name_blank(self, sign_up_page: Page, entity_signup):
        """TC09 - Blank Entity Name blocks sign up."""
        logger.info("TC09 - Testing blank entity name")
        entity_signup["entity_name"] = ""
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC09 - Blank entity name correctly blocked")

    def test_entity_type_unselected(self, sign_up_page: Page, entity_signup):
        """TC10 - Leaving Entity Type unselected blocks sign up."""
        logger.info("TC10 - Testing unselected entity type")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details(select_type=False)
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC10 - Unselected entity type correctly blocked")

    def test_state_of_incorporation_blank(self, sign_up_page: Page, entity_signup):
        """TC11 - Blank State of Incorporation blocks sign up."""
        logger.info("TC11 - Testing blank state of incorporation")
        entity_signup["state_of_incorporation"] = ""
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC11 - Blank state correctly blocked")

    def test_entity_name_leading_space(self, sign_up_page: Page, entity_signup):
        """TC17 - Entity Name starting with a space shows error, per RDS-900."""
        logger.info("TC17 - Testing leading space in entity name")
        entity_signup["entity_name"] = " Test Entity LLC"
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.page.get_by_text(ENTITY_NAME_LEADING_SPACE_ERROR)).to_be_visible()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC17 - Leading space correctly rejected")

    def test_state_of_incorporation_numbers_rejected(self, sign_up_page: Page, entity_signup):
        """TC18 - Numbers in State of Incorporation are rejected per RDS-900."""
        logger.info("TC18 - Testing numbers in state of incorporation")
        entity_signup["state_of_incorporation"] = "Georgia123"
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.page.get_by_text(STATE_FORMAT_ERROR).first).to_be_visible()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC18 - Numeric state correctly rejected")

    def test_state_of_incorporation_invalid_special_characters(self, sign_up_page: Page, entity_signup):
        """TC19 - Special characters outside hyphen/apostrophe are rejected."""
        logger.info("TC19 - Testing invalid special characters in state of incorporation")
        entity_signup["state_of_incorporation"] = "Ge0rgia!"
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.page.get_by_text(STATE_FORMAT_ERROR).first).to_be_visible()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC19 - Invalid special character correctly rejected")

    def test_state_of_incorporation_consecutive_special_characters(self, sign_up_page: Page, entity_signup):
        """TC20 - Consecutive spaces, hyphens, or apostrophes are rejected."""
        logger.info("TC20 - Testing consecutive special characters in state of incorporation")
        entity_signup["state_of_incorporation"] = "New--York"
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.page.get_by_text(STATE_FORMAT_ERROR).first).to_be_visible()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC20 - Consecutive hyphens correctly rejected")

    def test_entity_name_exceeds_max_length_rejected(self, sign_up_page: Page, entity_signup):
        """TC22 - Entity Name at 121 characters (one over the limit) is rejected."""
        logger.info("TC22 - Testing entity name at 121 characters")
        entity_signup["entity_name"] = "A" * (ENTITY_NAME_MAX_LENGTH + 1)
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC22 - 121-character entity name correctly rejected")

    def test_terms_checkbox_unchecked_blocks_sign_up(self, sign_up_page: Page, entity_signup):
        """TC24 - Sign Up is blocked if the Terms & Conditions checkbox is not checked."""
        logger.info("TC24 - Testing unchecked terms checkbox")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details(check_terms=False)
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC24 - Sign Up correctly blocked without terms agreement")

    def test_entity_legal_first_name_blank(self, sign_up_page: Page, entity_signup):
        """TC25 - Blank Legal First Name blocks sign up on the Entity page."""
        logger.info("TC25 - Testing blank first name on entity signup")
        entity_signup["first_name"] = ""
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC25 - Blank first name correctly blocked")

    def test_entity_legal_last_name_blank(self, sign_up_page: Page, entity_signup):
        """TC26 - Blank Legal Last Name blocks sign up on the Entity page."""
        logger.info("TC26 - Testing blank last name on entity signup")
        entity_signup["last_name"] = ""
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        expect(sign.loc_button_sign_up).to_be_disabled()
        logger.info("TC26 - Blank last name correctly blocked")

    # ── Edge ──────────────────────────────────────────────────────

    @pytest.mark.parametrize("entity_name", [
        "O'Brien & Sons, LLC",
        "Test Entity, Inc.",
    ])
    def test_entity_name_special_characters(self, sign_up_page: Page, entity_signup, entity_name):
        """TC12 - Entity Name with real-world special characters is accepted."""
        logger.info(f"TC12 - Testing entity name: {entity_name}")
        entity_signup["entity_name"] = entity_name
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up()
        logger.info(f"TC12 - Entity name accepted: {entity_name}")

    @pytest.mark.skip(reason="Not written: the maximum length for State of Incorporation is not confirmed")
    def test_state_of_incorporation_max_length(self, sign_up_page: Page, entity_signup):
        """TC21 - State of Incorporation at max length is accepted."""
        # TODO: ticket says "same as First/Last Name" — need that actual character
        # limit confirmed before writing this properly.
        pass

    @pytest.mark.skip(reason="Not written: product has not confirmed whether fields reset or persist")
    def test_toggle_retains_or_resets_entity_fields(self, sign_up_page: Page, entity_signup):
        """TC14 - Switching Entity -> Individual -> Entity: check if fields reset or persist."""
        logger.info("TC14 - Testing field persistence across toggles")
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.select_individual_account_type()
        sign.select_entity_account_type()
        entity_name_value = sign.page.get_by_role("textbox", name="Entity Name").input_value()
        logger.info(f"TC14 - Entity Name after toggle: '{entity_name_value}'")
        # TODO: assert expected behavior once confirmed with product — reset vs. persisted

    def test_same_email_individual_and_entity(self, sign_up_page: Page, entity_signup):
        """TC15 - An email already registered for an Individual account is rejected for Entity signup too."""
        logger.info("TC15 - Testing cross-account-type duplicate email")
        # The shared QA login account is a registered individual, so the server rejects this and creates nothing.
        entity_signup["email"] = QA_USER["email"]
        sign = EntitySignUp(sign_up_page, entity_signup)
        sign.select_entity_account_type()
        sign.entity_details()
        sign.submit_sign_up(wait_for_confirmation=False)  # a duplicate never reaches the confirmation page
        expect(sign.loc_duplicate_email).to_be_visible()
        logger.info("TC15 - Cross-type duplicate email correctly rejected")