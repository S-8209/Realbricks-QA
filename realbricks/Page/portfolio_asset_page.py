import re
import logging
from decimal import Decimal as D
from realbricks.Page.base_page import BasePage
from realbricks.Configs.constants import BASE_URL, TIMEOUT_LONG

logger = logging.getLogger(__name__)


def money(text: str) -> D:
    """'+ $1,129.32' / '$429.43' / '4.3%' -> Decimal."""
    m = re.search(r"-?[\d,]+(?:\.\d+)?", text.replace("$", ""))
    return D(m.group(0).replace(",", "")) * (-1 if re.search(r"-\s*\$?\d", text) and not m.group(0).startswith("-") else 1)


class PortfolioAssetPage(BasePage):
    """My Assets -> one property: /portfolio/assets/<propertyId>."""

    def open(self, property_id: int) -> None:
        self.page.goto(f"{BASE_URL}/portfolio/assets/{property_id}")
        self.page.get_by_text("Investment summary").wait_for(timeout=TIMEOUT_LONG)
        self.page.wait_for_function("() => !document.body.innerText.includes('$0.00 total') && /Quantity\\s*\\n?\\s*\\d/.test(document.body.innerText)", timeout=TIMEOUT_LONG)
        self.page.wait_for_timeout(2000)  # figures render after the first paint

    def _text(self) -> str:
        t = self.page.locator("body").inner_text()
        return t[: t.find("Important Information")] if "Important Information" in t else t

    def _after(self, label: str, pattern: str = r"[^\n]+") -> str:
        m = re.search(rf"{re.escape(label)}\s*\n\s*({pattern})", self._text())
        assert m, f"'{label}' not found on the asset page"
        return m.group(1).strip()

    def figures(self) -> dict:
        t = self._text()
        pos = re.search(r"Position\s*\n\s*(\$[\d,.]+)\s*\n\s*([\d.]+)%\s*\n?\s*\+?\s*(-?\$[\d,.]+)", t)
        assert pos, "Position block not found"
        return {
            "position": money(pos.group(1)),
            "position_gain_pct": D(pos.group(2)),
            "position_gain": money(pos.group(3)),
            "quantity": int(re.search(r"Quantity\s*\n\s*(\d+)", t).group(1)),
            "avg_price": money(self._after("Avg price paid")),
            "portfolio_volume": money(self._after("Portfolio volume")),
            "equity": money(self._after("Equity")),
            "total_investment": money(self._after("Total investment")),
            "total_gain": money(self._after("Total gain")),
            "last_dividend": money(self._after("Last dividend")),
            "all_time_earnings": money(self._after("All time earnings")),
            "lowest_ask": money(self._after("Lowest ask")),
            "highest_bid": money(self._after("Highest bid")),
            "week52_low": money(self._after("52 week low")),
            "week52_high": money(self._after("52 week high")),
        }
