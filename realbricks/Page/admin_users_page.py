import re
import logging
from decimal import Decimal as D
from playwright.sync_api import Page
from realbricks.Configs.constants import TIMEOUT_LONG

logger = logging.getLogger(__name__)
ADMIN_UI = "https://staging-backendui.realbricks.com"

COLUMNS = ["LEGAL NAME", "EMAIL", "ACCOUNT TYPE", "STATE", "CITY", "KYC APPROVED", "ADMIN APPROVED", "TRADING APPROVED", "INVESTMENT STATUS",
           "REGULATION D STATUS", "PROPERTIES INVESTED", "TOTAL VALUE", "SSN", "PHONE NUMBER", "REFERRAL CODE",
           "REFERRED BY USER", "SUBSCRIBE FOR SMS", "ONBOARDING STAGE", "REGISTERED ON", "ACTION"]
TABS = ["US Users", "Non-US Users", "Duplicate Users", "Rewarded Users"]


class AdminUsersPage:
    """Admin UI -> Users -> User Management (staging-backendui.realbricks.com/users)."""

    def __init__(self, page: Page):
        self.page = page
        self.rows = page.locator("tbody tr")
        self.search_box = page.get_by_placeholder("Search")
        self.page_size = page.get_by_role("combobox")

    def open(self, tab: str = "US Users") -> None:
        self.page.goto(f"{ADMIN_UI}/users#US")
        button = self.page.locator("button").filter(has_text=re.compile(rf"^\s*{re.escape(tab)}\s*$"))
        button.first.wait_for(timeout=TIMEOUT_LONG)
        if tab != "US Users":
            button.first.click()
        self.settle()

    def settle(self) -> None:
        """The table shows a spinner/empty row first; wait for real rows or the empty message."""
        self.page.wait_for_timeout(1500)
        self.page.wait_for_function(
            "() => document.querySelectorAll('tbody tr').length > 0 && !/loading/i.test(document.querySelector('tbody').innerText)", timeout=TIMEOUT_LONG)
        self.page.wait_for_timeout(500)

    def headers(self) -> list:
        return [h.inner_text().strip() for h in self.page.locator("th").all()]

    def search(self, text: str) -> None:
        self.search_box.fill(text)
        self.page.wait_for_timeout(2500)   # debounce + request
        self.settle()

    def emails(self) -> list:
        return [m.group(0) for r in self.rows.all() if (m := re.search(r"[\w.+-]+@[\w.-]+", r.inner_text()))]

    def row_for(self, email: str) -> dict:
        """The row for an email as {column: text}."""
        row = self.rows.filter(has_text=email).first
        row.wait_for(timeout=TIMEOUT_LONG)
        cells = [c.strip() for c in re.split(r"\t", row.inner_text())]
        cells = [re.sub(r"\s*\n+\s*", " ", c).strip() for c in cells]
        # First cell is "legal name | email" on separate lines inside one cell; the rest follow one per column
        first = re.sub(r"\s*\|\s*", " ", cells[0])
        values = [c for c in cells[1:] if c != ""]
        # name + email are cells[0] and (sometimes) cells[1]
        data = dict(zip(COLUMNS[2:], values[1:] if values and "@" in values[0] else values))
        data["EMAIL"] = email
        data["LEGAL NAME"] = first.strip()
        return data

    @staticmethod
    def money(text: str) -> D:
        return D(re.sub(r"[^\d.\-]", "", text))

    FILTERS = ["KYC APPROVED", "INVESTMENT STATUS", "REGULATION D STATUS", "ACCOUNT TYPE"]   # left to right; same names as their columns

    def choose_filter(self, name: str, option: str) -> None:
        """Pick an option in one of the four dropdown filters above the table."""
        select = self.page.locator("[aria-haspopup=listbox]").nth(self.FILTERS.index(name))
        select.click()
        self.page.get_by_role("option", name=option, exact=True).click()
        self.page.wait_for_timeout(3000)
        self.page.wait_for_function("() => document.querySelectorAll('tbody tr').length > 0", timeout=TIMEOUT_LONG)
        self.page.wait_for_timeout(500)

    def filter_options(self, name: str) -> list:
        select = self.page.locator("[aria-haspopup=listbox]").nth(self.FILTERS.index(name))
        select.click()
        options = [o.inner_text() for o in self.page.get_by_role("option").all()]
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(400)
        return options

    def column(self, name: str) -> list:
        """Text of one column for every row on the page (empty list when the table says there are no records)."""
        idx = COLUMNS.index(name)
        out = []
        for r in self.rows.all():
            cells = r.locator("td")
            if cells.count() > idx:
                out.append(cells.nth(idx).inner_text().strip())
        return out

    def sort_by(self, name: str) -> None:
        self.page.locator("th").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$", re.I)).first.click()
        self.page.wait_for_timeout(3000)
        self.settle()
