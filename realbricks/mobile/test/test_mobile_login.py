import logging
import pytest
from realbricks.Configs.constants import QA_USER
from realbricks.test_data.login_data import INVALID_EMAILS, INVALID_PINS, INVALID_PASSWORDS
from realbricks.mobile.screens.login_screen import LoginScreen

logger = logging.getLogger(__name__)
pytestmark = [pytest.mark.mobile, pytest.mark.regression]


class TestMobileLogin:
    def test_login(self, driver):
        """TC01 - valid login lands on the marketplace."""
        screen = LoginScreen(driver).login_full(QA_USER["email"], QA_USER["password"], "0000")
        assert screen.is_logged_in()

    @pytest.mark.parametrize("email,password", INVALID_PASSWORDS)
    def test_invalid_password_login(self, driver, email, password):
        """TC02 - wrong password / unknown user shows credentials error."""
        screen = LoginScreen(driver).login(email, password)
        assert screen.is_visible(screen.CREDS_ERROR)

    @pytest.mark.parametrize("email,password,pin", INVALID_PINS)
    def test_invalid_pin(self, driver, email, password, pin):
        """TC03 - valid credentials but wrong PIN shows PIN error."""
        screen = LoginScreen(driver).login_full(email, password, pin)
        assert screen.is_visible(screen.PIN_ERROR)

    @pytest.mark.parametrize("email", INVALID_EMAILS)
    def test_invalid_email(self, driver, email):
        """TC04 - malformed email is rejected (mobile: Continue stays disabled, no inline message)."""
        screen = LoginScreen(driver).enter_credentials(email, QA_USER["password"])
        assert not screen.login_enabled()

    def test_empty_email_login(self, driver):
        """TC05 - login disabled with empty email/password."""
        screen = LoginScreen(driver).enter_credentials("", "")
        assert not screen.login_enabled()

    def test_empty_password_login(self, driver):
        """TC06 - login disabled with empty password."""
        screen = LoginScreen(driver).enter_credentials("sm100@yopmail.com", "")
        assert not screen.login_enabled()
