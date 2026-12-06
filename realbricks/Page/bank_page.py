"""Payment Methods page and the Plaid sandbox bank-linking flow, as seen on staging (V 4.73)."""
import logging
import re

from playwright.sync_api import Page, expect

from realbricks.Configs.constants import BASE_URL
from realbricks.Page.base_page import BasePage

logger = logging.getLogger(__name__)

PAYMENT_URL = f"{BASE_URL}/account/payment"
BANK_ADDED = "Bank added successfully."
DELETE_OPTION = "Delete linked account"
MAKE_PRIMARY_OPTION = "Make primary payment method"
TOO_EARLY_TO_DELETE = "A bank can only be removed after 60 days from the date it was added."


class PaymentMethodsPage(BasePage):
    """Account > Payment Methods: the bank list, its row menu, Add new, and linking a bank through Plaid."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.heading = page.get_by_role("heading", name="Payment Methods")
        self.rows = page.locator(".payment-item")
        self.add_new = page.get_by_text("Add new", exact=True)
        self.add_bank_dialog_continue = page.locator("button.bank-btn")
        self.plaid_frame_element = page.locator('iframe[title="Plaid Link"]')
        self.notifications = page.locator(".ant-notification-notice, .ant-message-notice")

    # ── Page ──────────────────────────────────────────────────────────────────
    def open(self) -> "PaymentMethodsPage":
        # 'load' also waits for third-party scripts, which stall on staging
        self.page.goto(PAYMENT_URL, wait_until="domcontentloaded", timeout=120_000)
        expect(self.heading).to_be_visible(timeout=60_000)
        self.page.locator(".payment__items, .payment__addnote").first.wait_for()
        return self

    def wait_for_banks(self, count: int) -> "PaymentMethodsPage":
        """The list loads after the heading, so wait for the expected number of rows before reading it."""
        expect(self.rows).to_have_count(count, timeout=30_000)
        return self

    def row(self, last_four: str):
        """The bank row that ends in these four digits."""
        return self.rows.filter(has=self.page.locator(".payment-item__number", has_text=last_four))

    def numbers(self) -> list:
        return [t.strip() for t in self.rows.locator(".payment-item__number").all_inner_texts()]

    def primary_numbers(self) -> list:
        return [x.strip() for x in self.page.locator(".payment-item.primary .payment-item__number").all_inner_texts()]

    # ── Row menu ──────────────────────────────────────────────────────────────
    def open_menu(self, last_four: str) -> None:
        self.row(last_four).locator("span.icon-wrap.cursor-pointer").last.click()
        self.page.wait_for_timeout(500)

    def close_menu(self) -> None:
        """The menu is a popover that Escape does not close; clicking the heading does."""
        self.heading.click()
        self.page.locator(".ant-popover:visible").first.wait_for(state="hidden")

    def _menu_item(self, option: str):
        """Each row has its own menu in the page, so only count the one that is open."""
        return self.page.locator(".action-list__item:visible").filter(has_text=option)

    def choose(self, last_four: str, option: str) -> None:
        self.open_menu(last_four)
        self._menu_item(option).click()

    def option_visible(self, option: str) -> bool:
        return self._menu_item(option).count() > 0

    def confirm_if_asked(self) -> bool:
        """Press the confirm button if a confirmation dialog follows a delete. Returns True if there was one."""
        dialog = self.page.locator(".ant-modal-wrap:visible, .ant-popconfirm:visible").first
        try:
            dialog.wait_for(state="visible", timeout=2500)
        except Exception:
            return False
        dialog.get_by_role("button", name=re.compile(r"^(delete|yes|confirm|remove|ok)", re.I)).first.click()
        return True

    # ── Add a bank ────────────────────────────────────────────────────────────
    def add_bank(self, bank: str = "Chase", account: str = "Plaid Checking") -> None:
        """Add new > Realbricks dialog > Plaid sandbox. Ends when 'Bank added successfully.' is shown."""
        self.safe_click(self.add_new, "Add new")
        self.link_bank_from_dialog(bank, account)

    def link_bank_from_dialog(self, bank: str = "Chase", account: str = "Plaid Checking") -> None:
        """Start from the Realbricks 'uses Plaid to link your bank' dialog (opened by Add new or Buy Now)."""
        page = self.page
        # The dialog re-renders while Plaid loads behind it, so wait for Plaid's (hidden) frame first
        self.plaid_frame_element.wait_for(state="attached", timeout=90_000)
        self.safe_click(self.add_bank_dialog_continue, "Add bank dialog Continue")
        plaid = self.plaid_frame_element.content_frame
        plaid.get_by_role("button").first.wait_for(timeout=90_000)   # Plaid renders slowly
        skip_phone = plaid.get_by_role("button", name="Continue without phone number")
        skip_phone.or_(plaid.get_by_role("button", name=bank)).first.wait_for(timeout=90_000)
        if skip_phone.is_visible():
            self.safe_click(skip_phone, "Skip phone verification")
            self.safe_click(plaid.get_by_role("button", name="Continue", exact=True), "Plaid Continue")
        self.safe_click(plaid.get_by_role("button", name=bank), f"Select {bank}")

        with page.context.expect_page() as popup:
            self.safe_click(plaid.get_by_role("button", name="Continue to login"), "Continue to bank login")
        bank_window = popup.value
        self.safe_click(bank_window.get_by_role("button", name="Sign in"), "Bank Sign in")
        self.safe_click(bank_window.get_by_role("button", name="Get code"), "Bank Get code")
        self.safe_click(bank_window.get_by_role("button", name="Submit"), "Bank Submit code")
        self.safe_click(bank_window.locator("label").filter(has_text=account), f"Select {account}")
        self.safe_click(bank_window.get_by_role("button", name="Continue"), "Bank Continue")
        connect = bank_window.get_by_role("button", name="Connect account information")
        connect.wait_for()
        terms = bank_window.get_by_text("I have read and accept the")
        if terms.is_visible():
            terms.click()
        self.safe_click(connect, "Connect account information")
        if not bank_window.is_closed():
            bank_window.wait_for_event("close", timeout=60_000)
        self.safe_click(plaid.get_by_role("button", name="Finish without saving"), "Finish Plaid without saving")
        logger.info(f"{bank} / {account} submitted to Plaid")

    def close_add_bank_dialog(self) -> None:
        self.page.locator(".ant-modal-wrap:visible .ant-modal-close").first.click()
