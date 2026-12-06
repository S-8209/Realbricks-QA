import re
from appium.webdriver.common.appiumby import AppiumBy
from realbricks.mobile.screens.base_screen import BaseScreen
from realbricks.Configs.constants import INITIAL_SHARE_PRICE, PLATFORM_FEE


def to_number(text):
    """'$ 1,012.50' -> 1012.5"""
    return float(re.sub(r"[^0-9.]", "", text))


def after_label(label):
    """The value TextView that follows a label TextView."""
    return (AppiumBy.XPATH, f"(//android.widget.TextView[@text='{label}']/following::android.widget.TextView)[1]")


class BuyScreen(BaseScreen):
    """Verified on staging 1.0 (190): Marketplace > Initial Offerings > card > Buy > PIN > Create Order > Review buy order.
    Not yet captured (TODO): legal checkboxes after 'Place order', purchase-success screen."""
    NAV_MARKETPLACE = BaseScreen.acc_id("Marketplace")
    IO_TAB = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Initial Offerings")')
    FIRST_CARD = (AppiumBy.XPATH, "(//android.view.ViewGroup[contains(@content-desc,'Share Price')])[1]")
    BUY = BaseScreen.acc_id("Buy")
    # Create Order screen
    SHARE_INPUT = (AppiumBy.XPATH, "(//android.widget.EditText)[1]")
    MAX_CHIP = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionStartsWith("Max")')
    TOTAL_INVESTMENT = after_label("Total Investment (USD)")
    TOTAL_PURCHASE = after_label("Total Purchase (USD)")
    PREVIEW_ORDER = BaseScreen.acc_id("Preview Order")
    # Review buy order screen
    P_SHARES = after_label("Shares")
    P_PRICE = after_label("Price per share")
    P_FEE = after_label("Platform Fee")
    PAY_WALLET = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionStartsWith("Realbricks Wallet")')
    PAY_BANK = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionContains("***")')
    PLACE_ORDER = BaseScreen.acc_id("Place order")
    # TODO: legal checkboxes / agree button / success title (not captured: needs a real order)
    LEGAL_CHECKBOX = BaseScreen.acc_id("TODO_legal_checkbox")
    ATTEST_CHECKBOX = BaseScreen.acc_id("TODO_attest_checkbox")
    SUBSCRIPTION_CHECKBOX = BaseScreen.acc_id("TODO_subscription_checkbox")
    AGREE_TERMS = BaseScreen.acc_id("TODO_agree_to_terms")
    SUCCESS_TITLE = BaseScreen.acc_id("TODO_success_title")

    def start_buy(self, pin="0000"):
        self.click(self.NAV_MARKETPLACE)
        self.click(self.IO_TAB)
        self.click(self.FIRST_CARD)
        self.click(self.BUY)
        self.enter_pin(pin)
        self.click(self.acc_id("Confirm"))
        self.find(self.SHARE_INPUT)          # Create Order screen is up
        return self

    def enter_shares(self, amount):
        self.type(self.SHARE_INPUT, str(amount))
        return self

    def clear_shares(self):
        self.find(self.SHARE_INPUT).clear()
        return self

    def select_max(self):
        self.click(self.MAX_CHIP)
        return self

    def max_shares(self):
        """Chip reads 'Max (9.8%): 98'."""
        return int(self.find(self.MAX_CHIP).get_attribute("content-desc").split(":")[-1])

    def shares_value(self):
        return int(self.find(self.SHARE_INPUT).text)

    def place_order_values(self):
        return to_number(self.text_of(self.TOTAL_INVESTMENT)), to_number(self.text_of(self.TOTAL_PURCHASE))

    def preview_values(self):
        return {
            "shares": to_number(self.text_of(self.P_SHARES)),
            "price": to_number(self.text_of(self.P_PRICE)),
            "investment": to_number(self.text_of(self.TOTAL_INVESTMENT)),
            "fee": to_number(self.text_of(self.P_FEE)),
            "total": to_number(self.text_of(self.TOTAL_PURCHASE)),
        }

    @staticmethod
    def expected(shares):
        investment = shares * INITIAL_SHARE_PRICE
        return investment, investment + PLATFORM_FEE

    def preview_enabled(self):
        return self.is_enabled(self.PREVIEW_ORDER)

    def preview(self):
        self.click(self.PREVIEW_ORDER)
        return self

    def pay_with_wallet(self):
        self.click(self.PAY_WALLET)
        return self

    def pay_with_bank(self):
        self.click(self.PAY_BANK)
        return self

    def accept_legal_and_place(self):
        self.click(self.PLACE_ORDER)
        self.click(self.LEGAL_CHECKBOX)
        self.click(self.ATTEST_CHECKBOX)
        self.click(self.SUBSCRIPTION_CHECKBOX)
        self.click(self.AGREE_TERMS)
        return self

    def purchase_succeeded(self):
        return self.is_visible(self.SUCCESS_TITLE)
