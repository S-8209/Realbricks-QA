import logging

from playwright.sync_api import Page, expect
from realbricks.Page.base_page import BasePage
from realbricks.Configs.constants import DEFAULT_PIN, TIMEOUT_MEDIUM

logger = logging.getLogger(__name__)


class UserProfile(BasePage):
    """Page Object for the Account -> Profile page and its edit forms.

    The edit forms open as modals. Several need the 4-digit PIN first (Personal, Change password).
    Nothing here presses Save/Reset; validation tests only type and read the inline messages.
    """

    def __init__(self, page: Page):
        super().__init__(page)
        self.account_menu = page.locator(".accountnav__actions__item").nth(1)
        self.profile_link = page.get_by_role("link", name="Profile")
        self.heading = page.get_by_text("Account Details", exact=True)

        # Closed dialogs stay mounted (hidden, with their old contents), so only look at the visible one
        self.modal = page.locator(".ant-modal-wrap:visible .ant-modal-content").last
        self.modal_close = page.locator(".ant-modal-close:visible")    # closed dialogs stay mounted, so skip hidden icons
        self.save_button = self.modal.get_by_role("button", name="Save")
        self.confirm_button = self.modal.get_by_role("button", name="Confirm")
        self.continue_button = self.modal.get_by_role("button", name="Continue")
        self.reset_password_button = self.modal.get_by_role("button", name="Reset password")
        self.change_password_link = page.get_by_text("Change password", exact=True)
        self.password_inputs = self.modal.locator("input[type=password]")
        self.form_errors = self.modal.locator(".ant-form-item-explain-error")
        self.notifications = page.locator(".ant-notification-notice, .ant-message-notice")

    # ── Navigation ──

    def open(self) -> None:
        """Account menu -> Profile. Goes through the menu because a direct URL load drops the session."""
        self.safe_click(self.account_menu, "Account menu")
        self.safe_click(self.profile_link, "Profile link")
        self.heading.wait_for(state="visible", timeout=TIMEOUT_MEDIUM)

    def _edit_icon(self, section: str):
        return self.page.locator("div.profile__section__title", has=self.page.get_by_text(section, exact=True)).first.locator("svg").first

    def _enter_pin(self, pin: str) -> None:
        self.fill_pin(self.page, pin)
        self.safe_click(self.confirm_button, "Confirm PIN")

    # ── Opening the forms ──

    def click_edit(self, section: str) -> None:
        """Click a section's edit icon only (Personal then shows the PIN prompt)."""
        self.safe_click(self._edit_icon(section), f"Edit {section}")

    def open_address_form(self) -> None:
        self.click_edit("Address")
        self.modal.get_by_text("Edit your address").wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
        expect(self.field("address")).not_to_have_value("")    # saved values load after the form opens

    def open_identification_form(self) -> None:
        self.click_edit("Identification")
        self.modal.get_by_text("Edit identification details").wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
        expect(self.field("month")).not_to_have_value("")

    def open_personal_form(self, pin: str = DEFAULT_PIN) -> None:
        self.click_edit("Personal")
        self._enter_pin(pin)
        self.modal.get_by_text("Edit personal account details").wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
        expect(self.field("email")).not_to_have_value("")

    def open_change_password_form(self, current_password: str, pin: str = DEFAULT_PIN) -> None:
        """PIN, then the current password, which leads to the new-password form.
        The app skips steps it already verified earlier in the session, so follow whatever the dialog asks for."""
        self.safe_click(self.change_password_link, "Change password")
        self.modal.wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
        new_password_step = self.modal.get_by_text("Enter your new password")
        for _ in range(4):
            if new_password_step.is_visible():
                return
            pin_step = self.modal.get_by_text("Enter your 4-digit PIN")
            password_step = self.modal.get_by_text("Enter your current password")
            if pin_step.is_visible():
                self._enter_pin(pin)
                pin_step.wait_for(state="hidden", timeout=TIMEOUT_MEDIUM)    # let the PIN check finish before looking again
            elif password_step.is_visible():
                self.submit_current_password(current_password)
                password_step.wait_for(state="hidden", timeout=TIMEOUT_MEDIUM)
            self.page.wait_for_timeout(500)
        new_password_step.wait_for(state="visible", timeout=TIMEOUT_MEDIUM)

    def submit_current_password(self, current_password: str) -> None:
        """Step 2 of Change password, without waiting for the next step (used for the wrong-password case)."""
        self.safe_fill(self.modal.locator("#password"), current_password, "current password")
        self.safe_click(self.continue_button, "Continue")

    def start_change_password(self, pin: str = DEFAULT_PIN) -> None:
        """Change password up to the 'Enter your current password' step."""
        self.safe_click(self.change_password_link, "Change password")
        self._enter_pin(pin)
        self.modal.get_by_text("Enter your current password").wait_for(state="visible", timeout=TIMEOUT_MEDIUM)

    # ── Form fields ──

    def field(self, field_id: str):
        return self.modal.locator(f"#{field_id}")

    def set_field(self, field_id: str, value: str) -> None:
        """Type into a field and leave it, which is when the inline validation runs."""
        self.field(field_id).fill(value)
        self.page.keyboard.press("Tab")

    def field_errors(self, field_id: str) -> list:
        """Inline error messages under one field (scoped to its own form item)."""
        item = self.modal.locator(".ant-form-item", has=self.page.locator(f"#{field_id}"))
        return item.locator(".ant-form-item-explain-error").all_inner_texts()

    def field_error(self, field_id: str):
        """Locator for the error under one field, for expect(...) assertions that wait.
        Skips a message that is still animating out while the new one appears."""
        item = self.modal.locator(".ant-form-item", has=self.page.locator(f"#{field_id}"))
        return item.locator(".ant-form-item-explain-error:not(.ant-show-help-item-leave)")

    def set_new_password(self, new_password: str, confirm_password: str) -> None:
        self.password_inputs.nth(0).fill(new_password)
        self.password_inputs.nth(1).fill(confirm_password)
        self.page.keyboard.press("Tab")

    # ── Displayed values, menus ──

    def value_of(self, label: str):
        """The value shown next to a label in the Personal / Address / Identification sections."""
        row = self.page.locator(".data__field", has=self.page.get_by_text(label, exact=True))
        return row.locator(".data__field__value")

    def menu_link(self, name: str):
        """A link in the left-hand Account menu."""
        return self.page.locator("a[href^='/account']", has=self.page.get_by_text(name, exact=True))

    def header_link(self, name: str):
        return self.page.get_by_role("link", name=name, exact=True).first

    def ensure_open(self) -> None:
        """Back on the Profile page from wherever a test left the app, without reloading (that drops the session)."""
        if self.heading.is_visible():
            return
        if self.menu_link("Profile").is_visible():
            self.safe_click(self.menu_link("Profile"), "Profile menu link")
            self.heading.wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
        else:
            self.open()

    def log_out(self) -> None:
        """Left menu -> Log out, answering the confirmation dialog."""
        self.safe_click(self.page.get_by_text("Log out", exact=True), "Log out")
        self.modal.get_by_text("Are you sure you want to log out").wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
        self.safe_click(self.modal.get_by_role("button", name="Yes"), "Confirm log out")

    # ── Saving, cancelling, Reset login PIN ──

    def click_cancel(self) -> None:
        self.safe_click(self.modal.get_by_role("button", name="Cancel"), "Cancel")
        self.modal.wait_for(state="hidden", timeout=TIMEOUT_MEDIUM)

    def save_form(self, pin: str = DEFAULT_PIN) -> None:
        """Click Save (answering a PIN prompt if the app asks for one) and wait for the form to close."""
        self.safe_click(self.save_button, "Save")
        pin_prompt = self.modal.get_by_text("Enter your 4-digit PIN")
        if pin_prompt.is_visible():
            self._enter_pin(pin)
        self.modal.wait_for(state="hidden", timeout=TIMEOUT_MEDIUM)

    def start_reset_login_pin(self) -> None:
        """Open Reset login PIN: the app emails a verification code and asks for it."""
        self.safe_click(self.page.get_by_text("Reset login PIN", exact=True), "Reset login PIN")
        self.modal.get_by_text("Enter your verification code").wait_for(state="visible", timeout=TIMEOUT_MEDIUM)

    # ── Closing ──

    def close_form(self) -> None:
        """Dismiss whichever form is open without saving. Some dialogs (PIN, current password) have no
        close icon, so fall back to Escape."""
        open_dialogs = self.page.locator(".ant-modal-wrap:visible")
        for _ in range(3):
            if not open_dialogs.count():
                return
            if self.modal_close.count() and self.modal_close.first.is_visible():
                self.modal_close.first.click()
            else:
                self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(600)


class EntityUserProfile(BasePage):
    def __init__(self, page: Page):
        super().__init__(page)
