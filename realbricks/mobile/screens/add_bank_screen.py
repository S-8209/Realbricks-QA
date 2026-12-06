from appium.webdriver.common.appiumby import AppiumBy
from realbricks.mobile.screens.base_screen import BaseScreen


class AddBankScreen(BaseScreen):
    # Verified up to the Plaid intro screen (staging 1.0 (190)).
    ACCOUNT_TAB = BaseScreen.acc_id("Account")
    PAYMENT_METHODS = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionStartsWith("Payment Methods")')
    ADD_NEW = BaseScreen.acc_id("Add new")
    CONTINUE = BaseScreen.acc_id("Continue")   # Plaid intro screen
    # TODO: Plaid SDK screens + result toast are not captured yet (needs a user with no bank linked)
    TOAST = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textContains("Bank")')

    def open_add_bank(self):
        self.click(self.ACCOUNT_TAB)
        self.click(self.PAYMENT_METHODS)
        self.click(self.ADD_NEW)
        return self

    def tap_continue(self):
        self.click(self.CONTINUE)
        return self

    def connect_via_plaid(self, bank="Bank of America"):
        """TODO: Plaid sandbox steps. Capture them with a fresh user first."""
        self.tap_continue()
        raise NotImplementedError("Plaid screens not mapped yet")

    def toast_text(self):
        return self.text_of(self.TOAST)
