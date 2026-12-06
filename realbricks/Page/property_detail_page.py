import logging
import re
from decimal import Decimal
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import BASE_URL, TIMEOUT_MEDIUM
from realbricks.Page.base_page import BasePage

logger = logging.getLogger(__name__)


def first_open_property_name(page: Page) -> str:
    """Name of the first property on the Invest page that has an enabled Buy now button (the one a user sees first)."""
    # right after the PIN step the app is still finishing the login; going to Invest too early drops the session
    page.wait_for_url(lambda url: "/login" not in url, timeout=TIMEOUT_MEDIUM * 2)
    page.goto(BASE_URL, wait_until="domcontentloaded")
    cards = page.locator(".m-slider-block__bottom")
    cards.first.wait_for(state="attached", timeout=TIMEOUT_MEDIUM * 2)
    for card in cards.all():
        button = card.locator("button", has_text="Buy now")
        if button.count() and button.first.is_enabled():
            return card.locator("h4").first.inner_text().strip()
    raise AssertionError("no property with an enabled Buy now button on the Invest page")


class PropertyDetailPage(BasePage):
    """An Initial Offering property page (/property/initial/<id>), opened from a card on Invest."""

    def __init__(self, page: Page, property_name: str):
        super().__init__(page)
        self.property_name = property_name
        # Cards on carousel slides that aren't showing are aria-hidden, so use CSS rather than roles
        self.card_title = page.locator(".m-slider-block__bottom h4", has_text=re.compile(rf"^{re.escape(property_name)}$"))
        self.header_name = page.locator(".property-header__name")
        self.summary_line = page.locator(".basic-list")
        # Every label/value pair on the page is one of these three, each with a *__label and a *__value child
        self.pairs = page.locator(".prop-list__item, .details__item, .expanses__list__item")
        self.favorite_button = page.get_by_role("button", name="Favorite")
        self.buy_button = page.get_by_role("button", name="Buy").first
        self.book_call_button = page.get_by_role("button", name="Book a Call")
        self.view_all_photos = page.locator(".viewall")
        self.back_to_properties = page.get_by_text("View More Properties")
        self.faq_headers = page.locator(".ant-collapse-header")
        self.investment_amount = page.get_by_placeholder("Enter amount")
        self.performance_select = page.locator(".ant-select").first
        self.hypothetical_return = page.get_by_text(re.compile(r"^\$\s*-?[\d,]+\.\d{2} by \d{4}$"))
        self.pin_prompt = page.get_by_text("Enter your PIN")
        self.no_favorites = page.get_by_text("No favorites yet")

    # ── Navigation ──

    def open_from_invest(self) -> None:
        """Click the property's card on the Invest page and wait for its detail page."""
        logger.info(f"Opening property detail from Invest: {self.property_name}")
        self.safe_click(self.card_title.first, f"Click {self.property_name} card")
        self.page.wait_for_url(re.compile(r"/property/initial/\d+"), timeout=TIMEOUT_MEDIUM)
        expect(self.header_name).to_have_text(self.property_name, timeout=TIMEOUT_MEDIUM)

    def open_by_url(self, property_id: int) -> None:
        self.page.goto(f"{BASE_URL}/property/initial/{property_id}")
        expect(self.header_name).to_be_visible(timeout=TIMEOUT_MEDIUM)

    # ── Reading the page ──

    def value(self, label: str) -> str:
        """Value text next to a label, e.g. value('Total Shares') -> '1,000'. Labels may carry a trailing tooltip icon."""
        pair = self.pairs.filter(has=self.page.locator("[class*='__label']", has_text=re.compile(rf"^\s*{re.escape(label)}\s*$", re.I)))
        expect(pair.first).to_be_visible(timeout=TIMEOUT_MEDIUM)
        return pair.first.locator("[class*='__value']").inner_text().strip()

    def has_label(self, label: str) -> bool:
        """Whether the page shows a row with this label (not every property has mortgage rows, for example)."""
        return self.pairs.filter(has=self.page.locator("[class*='__label']", has_text=re.compile(rf"^\s*{re.escape(label)}\s*$", re.I))).count() > 0

    def values(self, label: str) -> list:
        """Every value shown for a label (some, like 'Purchase price', appear in more than one section)."""
        pair = self.pairs.filter(has=self.page.locator("[class*='__label']", has_text=re.compile(rf"^\s*{re.escape(label)}\s*$", re.I)))
        expect(pair.first).to_be_visible(timeout=TIMEOUT_MEDIUM)
        return [p.locator("[class*='__value']").inner_text().strip() for p in pair.all()]

    def money(self, label: str) -> Decimal:
        return self.to_decimal(self.value(label))

    @staticmethod
    def to_decimal(text: str) -> Decimal:
        """'$10,000.00' -> Decimal('10000.00'); '0.00%' -> Decimal('0.00'); '1,000' -> Decimal('1000')."""
        cleaned = re.sub(r"[^\d.\-]", "", text)
        assert cleaned, f"No number in '{text}'"
        return Decimal(cleaned)

    # ── FAQ ──

    def faq_titles(self) -> list:
        return [h.inner_text().strip() for h in self.faq_headers.all()]

    def toggle_faq(self, title: str) -> None:
        self.safe_click(self.faq_headers.filter(has_text=title).first, f"Toggle FAQ '{title}'")

    def faq_item(self, title: str):
        return self.page.locator(".ant-collapse-item").filter(has=self.faq_headers.filter(has_text=title))

    # ── Hypothetical investment calculator ──

    def set_investment_amount(self, amount: str) -> None:
        self.safe_fill(self.investment_amount, amount, "Enter investment amount")

    def choose_performance(self, option_text: str) -> None:
        """Pick a historical-performance option by keyboard: the list animates, so clicking an option is unreliable."""
        if option_text in self.performance_select.inner_text():
            return  # already selected
        self.safe_click(self.performance_select, "Open historical performance dropdown")
        options = self.page.locator(".ant-select-item-option")
        options.first.wait_for(state="attached", timeout=TIMEOUT_MEDIUM)
        titles = [o.inner_text().strip() for o in options.all()]
        current = next(i for i, t in enumerate(titles) if t in self.performance_select.inner_text())
        target = next(i for i, t in enumerate(titles) if option_text in t)
        key = "ArrowDown" if target > current else "ArrowUp"
        for _ in range(abs(target - current)):
            self.page.keyboard.press(key)
        self.page.keyboard.press("Enter")
        expect(self.performance_select).to_contain_text(option_text, timeout=TIMEOUT_MEDIUM)

    def project(self, amount: str, option_text: str) -> None:
        """Enter an amount, pick a scenario, and make sure the projection is showing. The projection line has been seen to
        disappear after the scenario changes (the amount field re-renders), so re-enter the amount if it is not back in 5s."""
        self.set_investment_amount(amount)
        self.choose_performance(option_text)
        for _ in range(3):
            try:
                self.hypothetical_return.wait_for(state="visible", timeout=5000)
                return
            except Exception:
                logger.warning("Projection line missing after changing scenario; re-entering the amount")
                self.set_investment_amount(amount)
        expect(self.hypothetical_return).to_be_visible(timeout=TIMEOUT_MEDIUM)

    def projected_return(self) -> tuple:
        """(projected value, year) from the 'Hypothetical return' line, e.g. '$2,591.12 by 2046'."""
        expect(self.hypothetical_return).to_be_visible(timeout=TIMEOUT_MEDIUM)
        m = re.search(r"\$\s*(-?[\d,]+\.\d{2}) by (\d{4})", self.hypothetical_return.inner_text())
        return Decimal(m.group(1).replace(",", "")), int(m.group(2))

    # ── Actions ──

    def open_book_a_call(self):
        """Book a Call opens the scheduling page in a new tab; returns that page."""
        with self.page.context.expect_page() as new_page:
            self.safe_click(self.book_call_button, "Click Book a Call")
        popup = new_page.value
        popup.wait_for_load_state()
        return popup

    def visible_image_count(self) -> int:
        return self.page.locator("img:visible").count()

    # ── Favorites ──

    def toggle_favorite(self) -> None:
        self.safe_click(self.favorite_button.first, "Click Favorite")

    def open_favorites(self) -> None:
        self.page.goto(f"{BASE_URL}/marketplace/favorites")
        # "No favorites yet" is also what shows while the list is still loading, so let it settle before reading
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_timeout(2500)
        expect(self.page.get_by_role("heading", name="Favorites").first).to_be_visible(timeout=TIMEOUT_MEDIUM)

    def is_favorited(self) -> bool:
        """Whether the property is on the Favorites page (the button's look does not change)."""
        self.open_favorites()
        return self.page.locator("h4", has_text=re.compile(rf"^{re.escape(self.property_name)}$")).count() > 0
