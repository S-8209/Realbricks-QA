"""Portfolio page: the Open Orders table and the My Assets table (with its Market Type column and Total row)."""
import re
from decimal import Decimal
from playwright.sync_api import Page
from realbricks.Configs.constants import PORTFOLIO_URL, TIMEOUT_LONG
from realbricks.Page.base_page import BasePage


def money(text: str) -> Decimal:
    """'$1,520.70' -> 1520.70; '- $7,639.44' -> -7639.44; 'NA' -> None."""
    m = re.search(r"[\d,]+(?:\.\d+)?", text or "")
    if not m:
        return None
    value = Decimal(m.group(0).replace(",", ""))
    return -value if "-" in (text or "").split("$")[0] else value


class PortfolioAssets(BasePage):
    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.open_orders = page.locator(".ant-table").first
        self.assets = page.locator(".ant-table").filter(has=page.locator("th", has_text="Market Type"))

    def open(self):
        # right after the PIN step the app is still redirecting: going to /portfolio too early drops the login
        self.page.wait_for_url(lambda url: "/login" not in url, timeout=TIMEOUT_LONG)
        self.page.goto(PORTFOLIO_URL, wait_until="domcontentloaded", timeout=TIMEOUT_LONG)
        self.assets.locator("tbody tr.ant-table-row").first.wait_for(timeout=TIMEOUT_LONG)
        return self

    # ── My Assets ────────────────────────────────────────────────────────────
    def headers(self):
        return [h.inner_text().strip() for h in self.assets.locator(".ant-table-thead th").all()]

    def asset_rows(self):
        """One dict per property row, keyed by column header; plus the row locator under '_row'."""
        heads = self.headers()
        rows = []
        for row in self.assets.locator("tbody tr.ant-table-row").all():
            cells = [c.inner_text().strip().replace("\\n", " ") for c in row.locator("td").all()]
            rows.append({**dict(zip(heads, cells)), "_row": row})
        return rows

    def total_cells(self):
        """The summary row at the bottom, as {header: text}."""
        heads = self.headers()
        cells = [c.inner_text().strip() for c in self.assets.locator(".ant-table-summary tr").first.locator("td").all()]
        return dict(zip(heads, cells))

    def column_left(self, header: str, in_row=None) -> float:
        """Left edge (px) of a column, read from the header cell or, with in_row, that row's cell in the same column."""
        index = self.headers().index(header)
        cell = (in_row.locator("td").nth(index) if in_row is not None
                else self.assets.locator(".ant-table-thead th").nth(index))
        return cell.bounding_box()["x"]

    # ── Open Orders ──────────────────────────────────────────────────────────
    def open_order_rows(self):
        return self.open_orders.locator("tbody tr.ant-table-row").all()

    def open_orders_empty(self) -> bool:
        return self.open_orders.locator(".ant-empty").count() > 0 and not self.open_order_rows()
