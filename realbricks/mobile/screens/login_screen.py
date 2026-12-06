from appium.webdriver.common.appiumby import AppiumBy
from realbricks.mobile.screens.base_screen import BaseScreen


class LoginScreen(BaseScreen):
    """Android locators verified on staging build 1.0 (190). """
    # Logged-out home
    HOME_LOGIN = BaseScreen.acc_id("Log in")
    # Login options
    SIGN_IN_EMAIL = BaseScreen.acc_id("Sign in with email")
    # Email form (inputs have no ids: order is email, password)
    EMAIL = (AppiumBy.XPATH, "(//android.widget.EditText)[1]")
    PASSWORD = (AppiumBy.XPATH, "//android.widget.EditText[@password='true']")
    CONTINUE = BaseScreen.acc_id("Continue")
    # PIN screen
    PIN_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Enter your 4-digit PIN")')
    PIN_CONFIRM = BaseScreen.acc_id("Confirm")
    # Logged-in marker (bottom nav)
    HOME_MARKER = BaseScreen.acc_id("Portfolio")
    # Error messages are exposed as accessibility ids
    CREDS_ERROR = BaseScreen.acc_id("Please enter a valid email and password.")
    PIN_ERROR = BaseScreen.acc_id("Please enter a valid pin.")
    # NOTE: no inline error for a malformed email on mobile: the Continue button just stays disabled.

    def open_email_form(self):
        self.wait_for_app_start(self.HOME_LOGIN)
        self.click(self.SIGN_IN_EMAIL)
        return self

    def enter_credentials(self, email, password):
        self.open_email_form()
        self.type(self.EMAIL, email)
        self.type(self.PASSWORD, password)
        return self

    def submit(self):
        self.hide_keyboard()
        self.click(self.CONTINUE)
        return self

    def login(self, email, password):
        return self.enter_credentials(email, password).submit()

    def login_full(self, email, password, pin):
        self.login(email, password)
        self.find(self.PIN_TITLE)            # wait for the PIN screen before typing
        self.enter_pin(pin)
        self.hide_keyboard()
        self.click(self.PIN_CONFIRM)
        return self

    def is_logged_in(self):
        return self.is_visible(self.HOME_MARKER)

    def login_enabled(self):
        return self.is_enabled(self.CONTINUE)
