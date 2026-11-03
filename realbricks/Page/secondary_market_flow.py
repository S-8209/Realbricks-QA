import logging
import re
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import (
    TIMEOUT_SHORT,
    TIMEOUT_MEDIUM,
    DEFAULT_PIN,
)

logger = logging.getLogger(__name__)


class BasePage:
    """Shared helpers and locators common to BOTH buy and sell flows."""

    def __init__(self, page: Page):
        self.page = page
        self.preview_order = page.get_by_role("button", name="Preview order")
        self.check_Box = page.locator("[class='ant-checkbox-input']")
        self.place_order_button = page.get_by_role("button", name="Place order")
        self.form_error = page.locator(".ant-form-item-explain-error")

    def wait_for_visible(self, selector: str, timeout: int = TIMEOUT_MEDIUM) -> None:
        logger.debug(f"Waiting for visible: {selector}")
        self.page.wait_for_selector(selector, state="visible", timeout=timeout)

    def safe_click(self, locator, description) -> None:
        try:
            locator.wait_for(state="visible", timeout=TIMEOUT_MEDIUM)
            locator.click()
            logger.info(f"Clicked: {description}")
        except Exception as e:
            logger.error(f"Click failed [{description}]: {e}")
            raise

    def safe_fill(self, locator, value: str, description: str = "") -> None:
        try:
            locator.wait_for(state="visible", timeout=TIMEOUT_SHORT)
            locator.fill(value)
            logger.info(f"Filled [{description}]: {value}")
        except Exception as e:
            logger.error(f"Fill failed [{description}]: {e}")
            raise

    def _fill_pin_on(self, target_page: Page, pin: str = DEFAULT_PIN, description: str = "filling PIN") -> None:
        logger.info("Filling PIN")
        for i, ch in enumerate(pin):
            target_page.locator(f"//input[@id='SingleInput-{i}']").fill(ch)
        logger.info(f"Clicked: {description}")

    def get_error_message(self) -> str:
        """Return the inline validation message currently shown on the trade form."""
        return self.form_error.text_content()

    def is_place_order_enabled(self) -> bool:
        """Check whether the Place Order button is currently clickable."""
        return self.place_order_button.is_enabled()


class S_buy_flow(BasePage):
    def __init__(self, page: Page, property_name: str = "RB Frame Investors"):
        super().__init__(page)
        # CSS instead of roles: cards on carousel slides that aren't showing are aria-hidden, and role locators skip them
        self.buy_click = page.locator(".m-slider-block__bottom").filter(
            has=page.locator("h4", has_text=re.compile(rf"^{re.escape(property_name)}$"))
        ).locator("button", has_text="Buy now")
        self.custom_share_amount = page.locator("#share")
        self.share_price = page.get_by_role("textbox", name="$")
        self.max_shares_amount = page.get_by_text("Max (9.8%):")
        self.best_ask = page.get_by_text("Best ask: $")
        self.last_price = page.get_by_text("Last price: $")

    # ── Individual steps — call these directly for negative/partial tests ──

    def open_buy_form(self) -> None:
        """Click Buy Now and enter PIN. Stops here — form is open, nothing filled yet."""
        # As the property list grows, the card can sit on a carousel slide that isn't showing, where a real click
        # can't reach it. Dispatching the click still runs the page's own handler.
        self.buy_click.wait_for(state="attached", timeout=TIMEOUT_MEDIUM)
        self.buy_click.dispatch_event("click")
        logger.info("Clicked: clicking buy button")
        self._fill_pin_on(self.page, DEFAULT_PIN, "filling PIN")

    def enter_share_quantity(self, share_selection: str, share_quantity: str = "") -> None:
        if share_selection == "custom":
            self.safe_fill(self.custom_share_amount, share_quantity, "filling share amount")
        elif share_selection == "max":
            self.click_max_shares()

    def enter_price(self, price_selection: str, price_value: str = "") -> None:
        if price_selection == "custom":
            self.safe_fill(self.share_price, price_value, "filling share price")
        elif price_selection == "best_ask":
            self.safe_click(self.best_ask, "Best ask i.e Lowest price")
        elif price_selection == "last_traded_price":
            self.safe_click(self.last_price, "last trade price")

    def click_max_shares(self) -> str:
        """Click Max and return whatever share amount it auto-fills.
        Useful for verifying Max respects the 9.8% ownership cap."""
        self.safe_click(self.max_shares_amount, "Max button for share amount")
        expect(self.custom_share_amount).not_to_have_value("")
        return self.custom_share_amount.input_value()

    def click_preview_order(self) -> None:
        self.safe_click(self.preview_order, "clicking preview order")

    def accept_terms_and_place_order(self) -> None:
        self.safe_click(self.check_Box, "checking terms checkbox")
        self.safe_click(self.place_order_button, "clicking place order button")

    # ── Full flow — convenience wrapper for smoke/positive tests ──

    def create_buy_order(self, share_selection, price_selection, share_quantity, price_value) -> None:
        logger.info(
            f"Creating buy order | share_selection={share_selection}, price_selection={price_selection}, "
            f"share_quantity={share_quantity}, price_value={price_value}"
        )
        self.open_buy_form()
        self.enter_share_quantity(share_selection, share_quantity)
        self.enter_price(price_selection, price_value)
        self.click_preview_order()
        self.accept_terms_and_place_order()
        logger.info("Buy order flow completed")


class S_portfolio_buy_flow(S_buy_flow):
    """Buy from Portfolio → My Assets → Trade (Buy tab is open by default).
    For properties the user already holds; S_buy_flow covers the marketplace listing."""

    def __init__(self, page: Page, property_name: str):
        super().__init__(page, property_name)
        self.portfolio_navigation = page.get_by_role("link", name="Portfolio")
        self.buy_click = page.locator(".ant-table-row", has_text=property_name).get_by_text("Trade")
        self.share_price = page.locator("#limit")

    def open_buy_form(self) -> None:
        """Navigate to Portfolio, open the Trade modal for the property, enter PIN."""
        self.safe_click(self.portfolio_navigation, "Navigate to portfolio")
        self.safe_click(self.buy_click, "Click trade button on property row")
        self._fill_pin_on(self.page, DEFAULT_PIN, "filling PIN")


class S_sell_flow(BasePage):
    def __init__(self, page: Page, property_name: str = None):
        """property_name: My Assets row to trade. None keeps the old behaviour (first Trade button)."""
        super().__init__(page)
        self.portfolio_navigation = page.get_by_role("link", name="Portfolio")
        if property_name:
            self.trade_button = page.locator(".ant-table-row", has_text=property_name).get_by_text("Trade")
        else:
            self.trade_button = page.locator(".ant-table-cell", has_text="Trade").first
        self.sell_flow = page.locator(".trade-tab-label", has_text="Sell")
        self.custom_share_amount = page.locator("#share").nth(1)
        self.custom_ask_price = page.locator("#limit").nth(1)
        # Buy and Sell tabs are both mounted, so only the visible error belongs to the Sell form
        self.form_error = page.locator(".ant-form-item-explain-error").locator("visible=true")
        self.all_share_button = page.get_by_text("All:")
        self.best_bid_button = page.get_by_text("Best bid: $")
        self.last_price_button = page.get_by_label("Sell").get_by_text("Last price: $")

    # ── Individual steps ──

    def open_sell_form(self) -> None:
        """Navigate to Portfolio, open the Trade modal, enter PIN, click Sell tab."""
        self.safe_click(self.portfolio_navigation, "Navigate to portfolio")
        self.safe_click(self.trade_button, "Click trade button on property row")
        self._fill_pin_on(self.page, DEFAULT_PIN, "filling PIN")
        self.safe_click(self.sell_flow, "Click sell tab")

    def enter_share_quantity(self, share_selection: str, share_quantity: str = "") -> None:
        if share_selection == "custom":
            self.safe_fill(self.custom_share_amount, share_quantity, "Enter custom share quantity")
        elif share_selection == "all":
            self.safe_click(self.all_share_button, "Click all shares button")

    def click_all_shares(self) -> str:
        """Click All and return the share amount it auto-fills (the user's full holding)."""
        self.safe_click(self.all_share_button, "Click all shares button")
        expect(self.custom_share_amount).not_to_have_value("")
        return self.custom_share_amount.input_value()

    def enter_price(self, price_selection: str, price_value: str = "") -> None:
        if price_selection == "custom":
            self.safe_fill(self.custom_ask_price, price_value, "Enter custom ask price")
        elif price_selection == "last_traded_price":
            self.safe_click(self.last_price_button, "Click last traded price button")
        elif price_selection == "best_bid":
            self.safe_click(self.best_bid_button, "Click best bid button")

    def click_preview_order(self) -> None:
        self.safe_click(self.preview_order, "Click preview order button")

    def accept_terms_and_place_order(self) -> None:
        self.safe_click(self.check_Box, "Check terms and conditions")
        self.safe_click(self.place_order_button, "Click place order button")

    # ── Full flow ──

    def create_sell_order(self, share_selection, price_selection, share_quantity, price_value) -> None:
        logger.info(
            f"Creating sell order | share_selection={share_selection}, price_selection={price_selection}, "
            f"share_quantity={share_quantity}, price_value={price_value}"
        )
        self.open_sell_form()
        self.enter_share_quantity(share_selection, share_quantity)
        self.enter_price(price_selection, price_value)
        self.click_preview_order()
        self.accept_terms_and_place_order()
        logger.info("Sell order flow completed")

class S_open_orders(BasePage):
    """Portfolio → Open orders: view, and cancel, a resting Secondary Market order."""

    def __init__(self, page: Page, property_name: str):
        super().__init__(page)
        self.property_name = property_name
        self.portfolio_navigation = page.get_by_role("link", name="Portfolio")
        self.order_details = page.locator(".ant-modal").filter(has_text="Order details")
        self.cancel_order_button = page.get_by_role("button", name="Cancel Order")
        self.edit_order_button = page.get_by_role("button", name="Edit Order")
        self.cancel_dialog = page.locator(".ant-modal").filter(has_text="Cancel your order?")
        self.back_button = self.cancel_dialog.get_by_role("button", name="Back")
        self.confirm_button = self.cancel_dialog.get_by_role("button", name="Confirm")
        # Edit form (second pop-up, opened from Edit Order); only one modal is visible at a time
        self.edit_modal = page.locator(".ant-modal:visible").last
        self.edit_share_quantity = self.edit_modal.locator("#share")
        self.edit_limit_price = self.edit_modal.locator("#limit")
        self.edit_preview_button = self.edit_modal.get_by_role("button", name="Preview order")
        # "Order cancelled" / "<side> order updated" result pop-up
        self.result_modal = page.locator(".ant-modal.success")
        self.result_done_button = self.result_modal.get_by_role("button", name="Done")
        # Prices this run has resting orders at, so fixture teardown can cancel them even after an edit
        self.cleanup_prices: set = set()

    def order_rows(self, side: str, price: str):
        """Open-order rows for this property; the Holdings table rows have no side/price so they never match."""
        return (
            self.page.locator(".ant-table-row")
            .filter(has_text=self.property_name).filter(has_text=side).filter(has_text=f"${price}")
        )

    def open_order_details(self, side: str, price: str) -> None:
        """Portfolio → the order's Edit link → PIN → order details pop-up."""
        self.safe_click(self.portfolio_navigation, "Navigate to portfolio")
        self.safe_click(self.order_rows(side, price).first.get_by_text("Edit", exact=True), "Click Edit on open order")
        self._fill_pin_on(self.page, DEFAULT_PIN, "filling PIN")
        self.wait_for_visible("text=Order details")

    def click_cancel_order(self) -> None:
        self.safe_click(self.cancel_order_button, "Click Cancel Order")

    def confirm_cancel(self) -> None:
        self.safe_click(self.confirm_button, "Confirm cancel")

    def cancel_order(self, side: str, price: str) -> None:
        logger.info(f"Cancelling open order | side={side}, price={price}")
        self.open_order_details(side, price)
        self.click_cancel_order()
        self.confirm_cancel()
        self._dismiss_result_modal()

    def _dismiss_result_modal(self) -> None:
        """The cancel/update result pop-up stays open and blocks the page until Done is clicked."""
        self.safe_click(self.result_done_button, "Click Done on result pop-up")
        self.result_modal.wait_for(state="hidden", timeout=TIMEOUT_MEDIUM)

    def read_order_details(self) -> dict:
        """Money rows of the order-details pop-up as floats, keyed by their on-screen label."""
        text = self.order_details.inner_text()
        labels = ("Estimated Credit", "Platform Fee", "Broker-Dealer/ATS Fee (1%)", "Estimated Net Credit")
        details = {}
        for label in labels:
            m = re.search(rf"{re.escape(label)}\s*\$\s*([\d,]+\.\d{{2}})", text)
            assert m, f"'{label}' not found in order details:\n{text}"
            details[label] = float(m.group(1).replace(",", ""))
        return details

    def read_buy_order_details(self) -> dict:
        """Money rows of a Buy order's details pop-up (labels differ from a Sell's) as floats."""
        text = self.order_details.inner_text()
        figures = {}
        for label in ("Total Investment (USD)", "Platform Fee", "Broker-Dealer/ATS Fee (1%)", "Total purchase (USD)"):
            m = re.search(rf"{re.escape(label)}\s*\$\s*([\d,]+\.\d{{2}})", text)
            assert m, f"'{label}' not found in order details:\n{text}"
            figures[label] = float(m.group(1).replace(",", ""))
        return figures

    def open_edit_form(self, side: str, price: str) -> None:
        self.open_order_details(side, price)
        self.safe_click(self.edit_order_button, "Click Edit Order")
        self.wait_for_visible("text=Edit " + side + " order")

    def read_edit_form_figures(self) -> dict:
        """Estimated Credit / fees / net as shown live in the edit form (floats)."""
        text = self.edit_modal.inner_text()
        figures = {}
        for label in ("Estimated Credit", "Platform fee", "Broker-Dealer/ATS Fee (1%)", "Estimated Net Credit"):
            m = re.search(rf"{re.escape(label)}\s*\$\s*([\d,]+\.\d{{2}})", text)
            assert m, f"'{label}' not found in edit form:\n{text}"
            figures[label] = float(m.group(1).replace(",", ""))
        return figures

    def edit_order(self, side: str, price: str, new_price: str = None, new_quantity: str = None) -> None:
        """Edit a resting order: open the form, change the fields, Preview, accept terms, Place order."""
        logger.info(f"Editing open order | side={side}, price={price}, new_price={new_price}, new_qty={new_quantity}")
        self.open_edit_form(side, price)
        if new_quantity is not None:
            self.safe_fill(self.edit_share_quantity, new_quantity, "Enter new share quantity")
        if new_price is not None:
            self.safe_fill(self.edit_limit_price, new_price, "Enter new limit price")
            self.cleanup_prices.add((side, new_price))
        self.safe_click(self.edit_preview_button, "Click Preview order")
        # "Accept partial fills" is also a checkbox but is ticked by default; the terms one starts unticked
        review = self.page.locator(".ant-modal").filter(has_text="Review")
        terms = review.locator("input.ant-checkbox-input:not(:checked)")
        self.safe_click(terms, "Check terms and conditions")
        self.safe_click(review.get_by_role("button", name="Place order"), "Click Place order")
        self._dismiss_result_modal()
