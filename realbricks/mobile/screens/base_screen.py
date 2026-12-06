import logging
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from realbricks.mobile.config import EXPLICIT_WAIT, COLD_START_WAIT

logger = logging.getLogger(__name__)


class BaseScreen:
    """Shared helpers. Locators are (strategy, value) tuples; prefer ACCESSIBILITY_ID."""

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, EXPLICIT_WAIT)

    @staticmethod
    def acc_id(value):
        return (AppiumBy.ACCESSIBILITY_ID, value)

    def find(self, locator):
        return self.wait.until(EC.presence_of_element_located(locator))

    def click(self, locator, timeout=None):
        wait = WebDriverWait(self.driver, timeout) if timeout else self.wait
        wait.until(EC.element_to_be_clickable(locator)).click()

    def wait_for_app_start(self, locator):
        """First tap of a flow: the app cold-starts after its data is cleared, which can be slow on an emulator."""
        self.click(locator, timeout=COLD_START_WAIT)

    def type(self, locator, text):
        el = self.find(locator)
        el.clear()
        if text:
            el.send_keys(text)

    def is_visible(self, locator, timeout=None):
        try:
            WebDriverWait(self.driver, timeout or EXPLICIT_WAIT).until(
                EC.visibility_of_element_located(locator))
            return True
        except Exception:
            return False

    def text_of(self, locator):
        return self.find(locator).text

    def is_enabled(self, locator):
        return self.find(locator).is_enabled()

    def enter_pin(self, pin):
        """The PIN screen has a hidden first EditText that drives the 4 dots: type the whole PIN into it."""
        self.find((AppiumBy.XPATH, "(//android.widget.EditText)[1]")).send_keys(pin)

    def type_digits(self, locator, digits):
        """Numeric fields (phone, SSN, EIN) only react to real key presses: send_keys sets the text but the app's
        'enable Continue' check never fires. Tap the field, then press each digit key."""
        self.find(locator).click()
        for ch in digits:
            self._press_keycode(7 + int(ch))            # KEYCODE_0 = 7 ... KEYCODE_9 = 16

    def _press_keycode(self, keycode):
        """Newer Appium servers take 'mobile: pressKey' (what the client sends); the Appium 1.22 on BrowserStack does
        not know it, so fall back to the older key-press endpoint it still supports."""
        try:
            self.driver.press_keycode(keycode)
        except Exception as e:
            if "Unknown mobile command" not in str(e):
                raise
            self.driver.command_executor._commands["legacyPressKeyCode"] = ("POST", "/session/$sessionId/appium/device/press_keycode")
            self.driver.execute("legacyPressKeyCode", {"keycode": keycode})

    def tap_at(self, x, y):
        """Tap a point on screen: for lists that are drawn but not exposed in the accessibility tree."""
        self.driver.execute_script("mobile: clickGesture", {"x": x, "y": y})

    def tap_text(self, text):
        self.click((AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().text("{text}")'))

    def hide_keyboard(self):
        """The soft keyboard covers the bottom buttons (Continue/Confirm); close it before tapping them."""
        try:
            self.driver.hide_keyboard()
        except Exception:
            pass
