"""Mobile sign-up: the steps mapped so far (email, password). Nothing here ever submits a valid password,
so no account is created."""
import pytest
from realbricks.mobile.screens.sign_up_screen import SignUpScreen
from realbricks.test_data.sign_up_data import INVALID_SIGNUP_EMAILS, INVALID_SIGNUP_PASSWORDS

pytestmark = [pytest.mark.mobile, pytest.mark.regression]

# Differences between the mobile app and the web, found on staging 1.0 (190)
MOBILE_ACCEPTS_DOT_EMAILS = {".user@example.com", "user.@example.com"}
MOBILE_STRIPS_SPACE_EMAILS = {"user name@example.com"}


class TestMobileSignUpEmail:
    def test_valid_email_reaches_password_step(self, driver):
        """TC01 - a valid email moves the wizard to 'Choose a password'."""
        screen = SignUpScreen(driver).reach_password_step()
        assert screen.is_visible(screen.PASSWORD_TITLE)

    @pytest.mark.parametrize("email", [
        pytest.param(e, marks=pytest.mark.xfail(
            strict=False,
            reason="Mobile ACCEPTS this email and moves to the password step; the web rejects it with 'Enter a valid email "
                   "address.' (local part starts/ends with a dot). Verified on staging 1.0 (190), Android emulator. "
                   "Remove once the app is fixed or the behaviour is confirmed as intended."))
        if e in MOBILE_ACCEPTS_DOT_EMAILS else e
        for e in INVALID_SIGNUP_EMAILS if e not in MOBILE_STRIPS_SPACE_EMAILS
    ])
    def test_invalid_email(self, driver, email):
        """TC02 - a malformed email is rejected: after tapping Continue the error shows and Continue disables."""
        screen = SignUpScreen(driver).open_email_step().enter_email(email)
        assert screen.continue_enabled(), "Continue is expected to stay enabled until tapped"
        screen.tap_continue()
        assert screen.is_visible(screen.INVALID_EMAIL_MSG)
        assert not screen.continue_enabled()
        assert not screen.is_visible(screen.PASSWORD_TITLE, timeout=2), "must not reach the password step"

    def test_email_with_space_is_stripped(self, driver):
        """TC02b - web rejects 'user name@example.com'; the mobile field silently removes the space, so the
        address becomes valid and the wizard moves on."""
        screen = SignUpScreen(driver).open_email_step().enter_email("user name@example.com")
        assert screen.field_text(screen.EMAIL) == "username@example.com"


class TestMobileSignUpPassword:
    @pytest.mark.parametrize("password", INVALID_SIGNUP_PASSWORDS)
    def test_invalid_password(self, driver, password):
        """TC03 - weak/blank/too-long password keeps Continue disabled (mobile shows no inline rule text)."""
        screen = SignUpScreen(driver).reach_password_step().enter_passwords(password)
        assert not screen.continue_enabled()

    def test_password_mismatch(self, driver):
        """TC04 - different confirm password shows 'Password does not match' and Continue disabled."""
        screen = SignUpScreen(driver).reach_password_step().enter_passwords("Test@123", "Test@124")
        assert screen.is_visible(screen.MISMATCH_MSG)
        assert not screen.continue_enabled()


class TestMobileSignUpReferral:
    @pytest.mark.skip(reason="TC-13 is checked by hand. Unfinished: on BrowserStack the individual flow never reached "
                             "'Verify your email', and the entity flow needs coordinate taps its Appium does not support.")
    @pytest.mark.mutating
    def test_tc13_unknown_referral_code_behaves_as_before(self, driver):
        """RDS-1056 TC-13 - Mobile sign-up is unchanged by the web referral check. Enter an unknown 15-letter code in
        'Have a referral code?' on the legal-name step and finish the wizard as an individual: the app is expected to reach 'Verify your
        email' as it did before the change. Creates one throwaway account on staging."""
        import random
        import string
        from realbricks.mobile.screens.sign_up_screen import random_email
        code = "".join(random.choice(string.ascii_uppercase) for _ in range(15))
        s = SignUpScreen(driver)
        s.reach_password_step(random_email()).enter_passwords("Test@123")
        s.tap_continue()
        s.choose_account_type(entity=False)
        s.enter_legal_name_with_referral("John", "Smith", code)
        s.enter_phone("1236547899")
        s.wait_for_verify_email()
        assert s.is_visible(s.VERIFY_EMAIL_TITLE)
