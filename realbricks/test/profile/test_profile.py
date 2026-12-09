import logging
import re

import pytest
from playwright.sync_api import expect

from realbricks.Configs.constants import QA_USER
from realbricks.Page.User_profile import UserProfile
from realbricks.conftest import _login
from realbricks.test_data.profile_data import (
    ADDRESS_INVALID, ADDRESS_VALID,
    IDENTIFICATION_INVALID, IDENTIFICATION_VALID,
    PERSONAL_INVALID,
    WRONG_CURRENT_PASSWORD, WRONG_CURRENT_PASSWORD_MSG,
    PASSWORD_RULE_MSG, PASSWORD_SPACE_MSG, WEAK_NEW_PASSWORDS, VALID_NEW_PASSWORD,
    EXPECTED_PROFILE, SSN_LAST_DIGITS, PHONE_FORMAT, ACCOUNT_MENU,
    ROUND_TRIP_APARTMENT, CODE_SENT_MSG,
)

logger = logging.getLogger(__name__)


def _ids(cases):
    return [f"{case[0]}={case[1][:14]!r}" for case in cases]


@pytest.fixture(scope="module")
def profile(browser):
    """One logged-in session for the whole module; each test opens and closes its own form.
    Only the test marked 'mutating' saves anything, and it puts the original value back."""
    ctx = browser.new_context()
    page = _login(ctx.new_page(), QA_USER)
    user_profile = UserProfile(page)
    user_profile.open()
    yield user_profile
    ctx.close()


@pytest.fixture(autouse=True)
def close_open_form(profile):
    yield
    profile.close_form()
    profile.ensure_open()    # navigation tests leave the Profile page; later tests expect to start on it


class TestAddressValidation:
    @pytest.mark.parametrize("field, value, message", ADDRESS_INVALID, ids=_ids(ADDRESS_INVALID))
    def test_invalid_value_is_rejected(self, profile, field, value, message):
        profile.open_address_form()
        profile.set_field(field, value)
        expect(profile.field_error(field)).to_have_text(message)
        expect(profile.save_button).to_be_disabled()

    @pytest.mark.parametrize("field, value", ADDRESS_VALID, ids=_ids(ADDRESS_VALID))
    def test_boundary_value_is_accepted(self, profile, field, value):
        profile.open_address_form()
        profile.set_field(field, value)
        expect(profile.field_error(field)).to_have_count(0)
        expect(profile.save_button).to_be_enabled()

    def test_country_and_state_are_locked(self, profile):
        profile.open_address_form()
        expect(profile.field("country")).to_have_js_property("readOnly", True)
        expect(profile.field("state")).to_have_js_property("readOnly", True)


class TestIdentificationValidation:
    @pytest.mark.parametrize("field, value, message", IDENTIFICATION_INVALID, ids=_ids(IDENTIFICATION_INVALID))
    def test_invalid_value_is_rejected(self, profile, field, value, message):
        profile.open_identification_form()
        profile.set_field(field, value)
        expect(profile.field_error(field)).to_have_text(message)
        expect(profile.save_button).to_be_disabled()

    @pytest.mark.parametrize("field, value", IDENTIFICATION_VALID, ids=_ids(IDENTIFICATION_VALID))
    def test_valid_value_is_accepted(self, profile, field, value):
        profile.open_identification_form()
        profile.set_field(field, value)
        expect(profile.field_error(field)).to_have_count(0)
        expect(profile.save_button).to_be_enabled()

    def test_citizenship_is_locked(self, profile):
        profile.open_identification_form()
        expect(profile.field("citizenship")).to_have_js_property("readOnly", True)


class TestPersonalValidation:
    def test_edit_asks_for_pin_first(self, profile):
        profile.click_edit("Personal")
        expect(profile.modal).to_contain_text("Enter your 4-digit PIN")
        expect(profile.field("email")).to_have_count(0)

    def test_legal_name_is_read_only(self, profile):
        profile.open_personal_form()
        expect(profile.field("firstName")).to_have_count(0)
        expect(profile.field("lastName")).to_have_count(0)
        expect(profile.modal).to_contain_text("Need to change your legal name?")

    @pytest.mark.parametrize("field, value, message", PERSONAL_INVALID, ids=_ids(PERSONAL_INVALID))
    def test_invalid_value_is_rejected(self, profile, field, value, message):
        profile.open_personal_form()
        profile.set_field(field, value)
        expect(profile.field_error(field)).to_have_text(message)
        expect(profile.save_button).to_be_disabled()


class TestChangePasswordValidation:
    def test_wrong_current_password_is_rejected(self, profile):
        profile.start_change_password()
        profile.submit_current_password(WRONG_CURRENT_PASSWORD)
        expect(profile.notifications.first).to_contain_text(WRONG_CURRENT_PASSWORD_MSG)
        expect(profile.modal).to_contain_text("Enter your current password")

    @pytest.mark.parametrize("label, password", WEAK_NEW_PASSWORDS, ids=[label for label, _ in WEAK_NEW_PASSWORDS])
    def test_weak_new_password_is_rejected(self, profile, label, password):
        profile.open_change_password_form(QA_USER["password"])
        profile.set_new_password(password, password)
        expect(profile.form_errors.first).to_contain_text(PASSWORD_RULE_MSG)
        expect(profile.reset_password_button).to_be_disabled()

    def test_password_with_space_is_rejected(self, profile):
        profile.open_change_password_form(QA_USER["password"])
        profile.set_new_password("Aa1@ bcdE", "Aa1@ bcdE")
        expect(profile.form_errors.first).to_contain_text(PASSWORD_SPACE_MSG)
        expect(profile.reset_password_button).to_be_disabled()

    def test_valid_new_password_enables_reset(self, profile):
        profile.open_change_password_form(QA_USER["password"])
        profile.set_new_password(VALID_NEW_PASSWORD, VALID_NEW_PASSWORD)
        expect(profile.form_errors).to_have_count(0)
        expect(profile.reset_password_button).to_be_enabled()   # not clicked: the password stays unchanged

    @pytest.mark.xfail(
        reason="Observed on staging: a confirmation that differs from the new password shows no error and "
               "Reset password stays enabled. Confirm whether the server rejects it on submit.",
        strict=False,
    )
    def test_mismatched_confirmation_is_rejected(self, profile):
        profile.open_change_password_form(QA_USER["password"])
        profile.set_new_password(VALID_NEW_PASSWORD, VALID_NEW_PASSWORD + "x")
        expect(profile.reset_password_button).to_be_disabled()


class TestProfileDisplay:
    """What the page shows for the logged-in user (read only)."""

    @pytest.mark.parametrize("label", ["First name", "Last name"])
    def test_name_is_shown(self, profile, label):
        expect(profile.value_of(label)).to_have_text(EXPECTED_PROFILE[label])

    def test_email_is_shown(self, profile):
        expect(profile.value_of("Email address")).to_have_text(re.compile(re.escape(QA_USER["email"]), re.I))

    def test_phone_is_shown_in_us_format(self, profile):
        expect(profile.value_of("Phone number")).to_have_text(re.compile(PHONE_FORMAT))

    @pytest.mark.parametrize("label", ["Street address", "Postal code", "City", "Country"])
    def test_address_is_shown(self, profile, label):
        # City may be upper-cased by the page, so compare without case
        expect(profile.value_of(label)).to_have_text(re.compile(re.escape(EXPECTED_PROFILE[label]), re.I))

    @pytest.mark.parametrize("label", ["Citizenship status", "Date of birth"])
    def test_identification_is_shown(self, profile, label):
        expect(profile.value_of(label)).to_have_text(EXPECTED_PROFILE[label])

    def test_ssn_is_masked(self, profile):
        ssn = profile.value_of("SSN")
        expect(ssn).to_have_text(re.compile(r"^XXX-XX-X\d{3}$"))
        expect(ssn).to_have_text(re.compile(re.escape(SSN_LAST_DIGITS) + "$"))


class TestProfileNavigation:
    @pytest.mark.parametrize("name, path", ACCOUNT_MENU, ids=[name for name, _ in ACCOUNT_MENU])
    def test_account_menu_link_opens_its_page(self, profile, name, path):
        profile.safe_click(profile.menu_link(name), f"menu: {name}")
        expect(profile.page).to_have_url(re.compile(re.escape(path) + r"/?$"))

    @pytest.mark.parametrize(
        "name, url_pattern",
        [
            pytest.param(
                "Invest", r"staging-fe\.realbricks\.com/?$",
                marks=pytest.mark.xfail(
                    reason="Observed on staging: the header 'Invest' item does nothing when clicked from Profile "
                           "or Portfolio, although the logo link goes home.",
                    strict=False,
                ),
            ),
            pytest.param("Portfolio", r"/portfolio$"),
        ],
    )
    def test_header_link_opens_its_page(self, profile, name, url_pattern):
        profile.safe_click(profile.header_link(name), f"header: {name}")
        expect(profile.page).to_have_url(re.compile(url_pattern))

    def test_logo_link_opens_marketplace_home(self, profile):
        profile.safe_click(profile.page.locator("a[href='/']").first, "logo")
        expect(profile.page).to_have_url(re.compile(r"staging-fe\.realbricks\.com/?$"))

    def test_greeting_shows_first_name(self, profile):
        expect(profile.page.get_by_text(f"Hi, {EXPECTED_PROFILE['First name']}")).to_be_visible()

    def test_log_out_ends_the_session(self, secondary_non_mutating_user):
        """Own session, and a different user: the app allows one active session per user, so logging the QA user
        in a second time (or out) would end the shared Profile session."""
        own = UserProfile(secondary_non_mutating_user)
        own.open()
        own.log_out()
        # Logging out lands on the public home page, not /login
        expect(secondary_non_mutating_user).not_to_have_url(re.compile(r"/account"))
        expect(secondary_non_mutating_user.get_by_role("link", name="Log in")).to_be_visible()
        expect(secondary_non_mutating_user.get_by_text("Hi,")).to_have_count(0)


class TestProfileForms:
    def test_cancel_discards_changes(self, profile):
        profile.open_address_form()
        original_city = profile.field("city").input_value()
        profile.set_field("city", "Changedcity")
        profile.click_cancel()
        profile.open_address_form()
        expect(profile.field("city")).to_have_value(original_city)
        expect(profile.value_of("City")).to_have_text(re.compile(re.escape(original_city), re.I))

    def test_reset_login_pin_sends_a_code(self, profile):
        profile.start_reset_login_pin()
        expect(profile.notifications.first).to_contain_text(CODE_SENT_MSG)
        expect(profile.modal).to_contain_text(QA_USER["email"])
        expect(profile.continue_button).to_be_disabled()    # nothing entered yet

    @pytest.mark.mutating
    def test_saved_address_change_is_shown_and_can_be_restored(self, profile):
        """Round trip on the apartment number: save a value, see it on the page, then put the original back."""
        profile.open_address_form()
        original = profile.field("aptNumber").input_value()
        profile.close_form()
        try:
            profile.open_address_form()
            profile.set_field("aptNumber", ROUND_TRIP_APARTMENT)
            profile.save_form()
            expect(profile.value_of("Street address")).to_contain_text(ROUND_TRIP_APARTMENT)
        finally:
            profile.ensure_open()
            profile.open_address_form()
            profile.set_field("aptNumber", original)
            profile.save_form()
        expect(profile.value_of("Street address")).not_to_contain_text(ROUND_TRIP_APARTMENT)
