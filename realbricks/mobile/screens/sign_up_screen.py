import random
import time
from appium.webdriver.common.appiumby import AppiumBy
from realbricks.mobile.screens.base_screen import BaseScreen


def random_email(prefix="sl"):
    """Same scheme as the web suite: a throwaway yopmail address."""
    return f"{prefix}{random.randint(1, 200_000)}@yopmail.com"


class SignUpScreen(BaseScreen):
    """Mobile sign-up is a wizard. Mapped so far (staging 1.0 (190), Android):
    home 'Sign Up' > 'Continue with Email' > [1] email > [2] choose a password > ... (not mapped yet)."""
    HOME_SIGN_UP = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Sign Up")')
    CONTINUE_WITH_EMAIL = BaseScreen.acc_id("Continue with Email")
    CONTINUE = BaseScreen.acc_id("Continue")
    # Step 1: email
    EMAIL = (AppiumBy.XPATH, "(//android.widget.EditText)[1]")
    INVALID_EMAIL_MSG = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Please enter valid email address")')
    # Step 2: password
    PASSWORD_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Choose a password")')
    PASSWORD = (AppiumBy.XPATH, "(//android.widget.EditText)[1]")
    CONFIRM_PASSWORD = (AppiumBy.XPATH, "(//android.widget.EditText)[2]")
    MISMATCH_MSG = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Password does not match")')

    def open_email_step(self):
        self.wait_for_app_start(self.HOME_SIGN_UP)
        # On a slow emulator the first tap can land before the screen is ready: retry it if the next step doesn't show.
        for attempt in range(3):
            if self.is_visible(self.CONTINUE_WITH_EMAIL, timeout=10):
                break
            if attempt < 2:
                try:
                    self.click(self.HOME_SIGN_UP, timeout=5)
                except Exception:
                    pass   # already moved on; just keep waiting for the next step
        self.click(self.CONTINUE_WITH_EMAIL)
        self.find(self.EMAIL)
        return self

    def enter_email(self, email):
        self.type(self.EMAIL, email)
        self.hide_keyboard()
        return self

    def field_text(self, locator):
        return self.find(locator).text

    def continue_enabled(self):
        return self.is_enabled(self.CONTINUE)

    def tap_continue(self):
        self.hide_keyboard()
        self.click(self.CONTINUE)
        return self

    def reach_password_step(self, email=None):
        self.open_email_step().enter_email(email or random_email()).tap_continue()
        self.find(self.PASSWORD_TITLE)
        return self

    def enter_passwords(self, password, confirm=None):
        self.type(self.PASSWORD, password)
        self.type(self.CONFIRM_PASSWORD, password if confirm is None else confirm)
        self.hide_keyboard()
        return self

    # ── Profile steps (Android, staging 1.0 (190)) ─────────────────────────────
    ENTITY_OPTION = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Entity")')
    NAME_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Enter your legal name")')
    PHONE_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Enter your phone number")')
    ENTITY_INFO_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Enter your entity information")')
    ENTITY_TYPE = BaseScreen.acc_id("Select Entity Type")
    VERIFY_EMAIL_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Verify your email")')
    # The entity-type list is drawn but not in the accessibility tree: tap by position (centre of each row, 1080x2400)
    ENTITY_TYPE_ROWS = {"Revocable Trust": 1087, "Irrevocable Trust": 1204, "Limited Partnership": 1321,
                        "LLC": 1436, "Corporation": 1554}
    # Top-right X on the "Verify your email" page: closes the wizard and returns to the logged-out home
    VERIFY_CLOSE = (AppiumBy.XPATH, "//android.view.ViewGroup[@clickable='true' and @bounds='[939,181][1014,256]']")

    def pick_from_list(self, dropdown, x, y, attempts=3):
        """Open a drawn dropdown and tap a row by position. A tap sent while the list is still animating in is lost, so
        wait first, and open it again if the dropdown still shows its placeholder afterwards."""
        for _ in range(attempts):
            self.click(dropdown)
            time.sleep(1.5)
            self.tap_at(x, y)
            time.sleep(1)
            if not self.driver.find_elements(*dropdown):      # the placeholder label is replaced by the chosen value
                return self
        raise AssertionError(f"could not choose the item at ({x}, {y}) from {dropdown}")

    def choose_account_type(self, entity=True):
        if entity:
            self.click(self.ENTITY_OPTION)
        self.click(self.CONTINUE)
        self.find(self.NAME_TITLE)
        return self

    def enter_legal_name(self, first, last):
        self.type((AppiumBy.XPATH, "(//android.widget.EditText)[1]"), first)
        self.type((AppiumBy.XPATH, "(//android.widget.EditText)[2]"), last)
        self.hide_keyboard()
        self.click(self.CONTINUE)
        self.find(self.PHONE_TITLE)
        return self

    # The referral code is optional and sits on the "Enter your legal name" step, behind a "Have a referral code?" link
    HAVE_REFERRAL = BaseScreen.acc_id("Have a referral code?")

    def enter_legal_name_with_referral(self, first, last, referral_code):
        """Same as enter_legal_name, but opens the referral field first and fills it (third text box on the step)."""
        self.find(self.NAME_TITLE)
        self.type(self.edit(1), first)
        self.type(self.edit(2), last)
        self.hide_keyboard()
        self.click(self.HAVE_REFERRAL)
        self.type(self.edit(3), referral_code)
        self.hide_keyboard()
        self.click(self.CONTINUE)
        self.find(self.PHONE_TITLE)
        return self

    def enter_phone(self, digits):
        self.type_digits((AppiumBy.XPATH, "(//android.widget.EditText)[1]"), digits)
        self.hide_keyboard()
        self.click(self.CONTINUE)
        return self

    def enter_entity_info(self, name, entity_type, state):
        self.find(self.ENTITY_INFO_TITLE)
        self.type((AppiumBy.XPATH, "(//android.widget.EditText)[1]"), name)
        self.hide_keyboard()
        self.pick_from_list(self.ENTITY_TYPE, 540, self.ENTITY_TYPE_ROWS[entity_type])
        self.type((AppiumBy.XPATH, "(//android.widget.EditText)[2]"), state)
        self.hide_keyboard()
        self.click(self.CONTINUE)
        return self

    def wait_for_verify_email(self):
        """The final submit can be slow, and on the emulator it sometimes shows 'No internet connection' first.
        Wait, and tap Continue again if the page never moves on."""
        for attempt in range(3):
            if self.is_visible(self.VERIFY_EMAIL_TITLE, timeout=25):
                return self
            try:
                self.click(self.CONTINUE, timeout=3)
            except Exception:
                pass
        self.find(self.VERIFY_EMAIL_TITLE)
        return self

    def close_verify_page(self):
        self.tap_at(976, 218)
        return self

    # ── After login: PIN, documents, address, tax ids ──────────────────────────
    CREATE_PIN_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Create a 4-digit PIN")')
    SAVE_PIN = BaseScreen.acc_id("Save PIN")
    REENTER_PIN_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Re-enter your PIN")')
    CONFIRM = BaseScreen.acc_id("Confirm")
    DOCS_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Entity documentation")')
    PIN_FIELD = (AppiumBy.XPATH, "(//android.widget.EditText)[1]")

    def set_pin(self, pin):
        self.find(self.CREATE_PIN_TITLE)
        self.type_digits(self.PIN_FIELD, pin)
        self.hide_keyboard()
        self.click(self.SAVE_PIN)
        self.find(self.REENTER_PIN_TITLE)
        self.type_digits(self.PIN_FIELD, pin)
        self.hide_keyboard()
        self.click(self.CONFIRM)
        return self

    DOC_TYPE = BaseScreen.acc_id("Select document type")
    DOC_TYPE_ROWS = {"Articles of Incorporation": 1528, "Certificate of Formation": 1630, "Abstract of Trust": 1730,
                     "Certificate of Good Standing": 1832, "Other": 1934}
    UPLOAD_AREA = (AppiumBy.XPATH, "//android.view.ViewGroup[starts-with(@content-desc,'Upload document')]")
    TAKE_PHOTO = BaseScreen.acc_id("Take new photo")
    SHUTTER = BaseScreen.acc_id("Shutter")
    CAMERA_DONE = BaseScreen.acc_id("Done")          # the camera app asks to keep the photo
    DOC_SELECTED = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Selected documents")')

    def upload_entity_document(self, doc_type="Articles of Incorporation"):
        """Pick a document type, then add the file with the emulator's camera (no file has to be on the device)."""
        self.find(self.DOCS_TITLE)
        self.pick_from_list(self.DOC_TYPE, 540, self.DOC_TYPE_ROWS[doc_type])
        self.click(self.UPLOAD_AREA)
        self.click(self.TAKE_PHOTO)
        self.click(self.SHUTTER, timeout=30)
        self.click(self.CAMERA_DONE, timeout=30)
        self.find(self.DOC_SELECTED)
        return self

    def log_in_after_verification(self, email, password):
        """Back in the app after the email is verified: log in, which routes to PIN setup. The first tap on Continue
        is sometimes swallowed while the form settles, so tap it again if the PIN page doesn't come up."""
        from realbricks.mobile.screens.login_screen import LoginScreen
        LoginScreen(self.driver).enter_credentials(email, password)
        self.hide_keyboard()
        for attempt in range(3):
            try:
                self.click(self.CONTINUE, timeout=5)
            except Exception:
                pass
            if self.is_visible(self.CREATE_PIN_TITLE, timeout=15):
                return self
        self.find(self.CREATE_PIN_TITLE)
        return self

    ADDRESS_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Provide contact details")')
    STATE_DROPDOWN = BaseScreen.acc_id("Select state")
    SAME_ADDRESS = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("My entity address is the same as my residential address")')

    def edit(self, n):
        return (AppiumBy.XPATH, f"(//android.widget.EditText)[{n}]")

    # The state list is drawn (not in the accessibility tree) and shows two rows. A swipe moves the page behind it, but
    # a slow drag inside the list scrolls it without momentum: 7 drags of 240px bring Georgia into the first row.
    STATE_LIST_FIRST_ROW = (294, 1656)
    GEORGIA_DRAGS = 7

    def pick_georgia(self):
        self.click(self.STATE_DROPDOWN)
        time.sleep(1.5)
        for _ in range(self.GEORGIA_DRAGS):
            self.driver.execute_script("mobile: dragGesture", {"startX": 294, "startY": 1840, "endX": 294, "endY": 1600, "speed": 400})
            time.sleep(0.5)
        self.tap_at(*self.STATE_LIST_FIRST_ROW)
        time.sleep(1)

    def enter_address(self, street, city, zip_code):
        self.find(self.ADDRESS_TITLE)
        self.type(self.edit(1), street)
        self.type(self.edit(3), city)
        self.hide_keyboard()
        self.pick_georgia()
        self.type_digits(self.edit(4), zip_code)
        self.hide_keyboard()
        time.sleep(1)
        self.tap_at(90, 1650)          # the checkbox itself: tapping its label text does not toggle it
        time.sleep(1)
        self.scroll_down()
        return self

    def scroll_down(self):
        self.driver.execute_script("mobile: swipeGesture", {"left": 100, "top": 900, "width": 880, "height": 1200,
                                                            "direction": "up", "percent": 0.8})
        time.sleep(1)

    TAX_TITLE = (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Provide your contact information")')
    DOB_FIELD = (AppiumBy.XPATH, "(//android.widget.EditText)[3]")

    def enter_tax_ids(self, ssn, ein):
        self.find(self.TAX_TITLE)
        self.type_digits(self.edit(1), ssn)
        self.type_digits(self.edit(2), ein)
        self.hide_keyboard()
        return self
