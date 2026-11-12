import logging
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import TIMEOUT_LONG
from realbricks.Page.admin_users_page import ADMIN_UI

logger = logging.getLogger(__name__)
assert ADMIN_UI == "https://staging-backendui.realbricks.com", "Alto offering tests are staging-only: each property/offering they create cannot be deleted"


class AdminPropertyPage:
    """Admin UI -> Property Management -> Add Property (staging-backendui.realbricks.com/properties/addProperty)."""

    def __init__(self, page: Page):
        self.page = page
        self.alto_section = page.get_by_text("Alto Offering", exact=True)
        self.alto_label = page.get_by_text("Create Offering in Alto", exact=True)
        self.alto_checkbox = page.locator("label").filter(has_text="Create Offering in Alto").locator("input[type=checkbox]")
        self.save_as_draft = page.get_by_role("button", name="SAVE AS DRAFT")
        self.publish = page.get_by_role("button", name="PUBLISH")

    def open_add_property(self) -> None:
        self.page.goto(f"{ADMIN_UI}/properties/addProperty")
        expect(self.page.get_by_text("Basic Details", exact=True)).to_be_visible(timeout=TIMEOUT_LONG)
        self.page.wait_for_timeout(1500)

    # ── Filling the form (minimum required fields; Issuer is not required right now) ──

    def _pick(self, index: int, option: str) -> None:
        self.page.locator("[aria-haspopup=listbox]").nth(index).click()
        self.page.get_by_role("option", name=option, exact=True).first.click()
        self.page.wait_for_timeout(500)

    def _pick_city(self) -> None:
        """The city list loads after the state is chosen (it first shows 'Please Select State'), so wait for real options
        and confirm the pick took: an empty select reads as a zero-width space."""
        city = self.page.locator("[aria-haspopup=listbox]").nth(3)
        for _ in range(5):
            if city.get_attribute("aria-expanded") == "true":
                self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(500)
            city.click()
            real = self.page.get_by_role("option").filter(has_not_text="Please Select State")
            try:
                real.first.wait_for(timeout=8000)
            except Exception:
                self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(1500)
                continue
            real.first.click()
            self.page.wait_for_timeout(600)
            if city.inner_text().replace("\u200b", "").strip():
                return
        raise AssertionError("Could not choose a city")

    def _choose_status_rented(self) -> None:
        radios = self.page.locator("input[name=propertyStatus]")
        label = self.page.get_by_text("Rented", exact=True).first
        for _ in range(4):
            label.scroll_into_view_if_needed()
            label.click(force=True)
            self.page.wait_for_timeout(500)
            if self.page.locator("input[name=propertyStatus]:checked").count():
                return
        raise AssertionError(f"Could not choose the property status ({radios.count()} radios)")

    def fill_minimum(self, name: str, image_paths: list) -> None:
        """Every field the form will not submit without. Four images are required ('Upload At Least 4 Property Image')."""
        import re
        f = lambda field, value: self.page.locator(f"[name={field}]").first.fill(value)
        f("propertyName", name)
        self._pick(0, "Single Family")                       # property type
        for field, value in (("bedrooms", "3"), ("bathrooms", "2"), ("propertyArea", "1200"), ("yearOfConstruction", "2015"),
                             ("averageMonthlyRental", "120"), ("minimumPurchase", "10"), ("streetAddress", "1 Test Street")):
            f(field, value)
        self.page.locator("input[placeholder='mm/dd/yyyy']").nth(0).fill("12/31/2030")   # duration
        self._pick(2, "Alabama")
        for field, value in (("zipCode", "35004"), ("latitude", "33.5"), ("longitude", "-86.8"), ("description", "QA test property")):
            f(field, value)
        self._choose_status_rented()
        f("occupancyRate", "90"); f("avgRentTime", "30")
        self._pick(4, "TBD")                                                             # dividend yield type
        self.page.locator("input[placeholder='mm/dd/yyyy']").nth(1).fill("01/01/2027")   # dividend date
        for field, value in (("managementPartnerName", "QA Partner"), ("brokerDescription", "QA partner description"),
                             ("marketName", "QA Market"), ("locality", "QA Locality"), ("marketDescription", "QA market description"),
                             ("purchasePrice", "10000"), ("lowAppreciation", "2"), ("lowDividend", "1"), ("averageAppreciation", "4"),
                             ("averageDividend", "2"), ("highAppreciation", "6"), ("highDividend", "4"), ("addMortageAmount", "0"),
                             ("addMortageInterestRate", "1"), ("addIPOSharePrice", "10"), ("addTotalNoOfShares", "1000"),
                             ("equityRaised", "10000"), ("addImprovements", "0"), ("addClosingsOfferingsAndHoldingCost", "0"),
                             ("addRealbricksSourcingFees", "0"), ("addRealBricksAUMFee", "1"), ("addRealBricksAUMFeePurchase", "1"),
                             ("propertyMgmtFeesMin", "1")):
            f(field, value)
        self.page.locator("label").filter(has_text=re.compile(r"^\s*New\s*$")).locator("input[type=checkbox]").first.check(force=True)  # tag
        self.page.locator("input[name=propertyImages]").set_input_files(image_paths)
        self.page.wait_for_timeout(3000)
        self._pick_city()   # last: choosing it earlier was seen to be cleared by later edits

    def publish_and_capture(self) -> dict:
        """Click PUBLISH; return the create request body and the server's answer."""
        import json
        with self.page.expect_response(lambda r: r.url.endswith("/api/v1/properties") and r.request.method == "POST", timeout=60000) as info:
            self.publish.click()
        resp = info.value
        try:
            body = resp.json()
        except Exception:
            body = {"raw": resp.text()[:500]}
        return {"status": resp.status, "request": json.loads(resp.request.post_data or "{}"), "response": body}

    # ── Alto documents (shown once 'Create Offering in Alto' is selected) ──

    def attach_alto_documents(self, operating_pdf: str, purchase_pdf: str) -> None:
        """Select both PDFs and press UPLOAD DOCUMENTS. The button stays disabled until BOTH are selected."""
        files = self.page.locator("input[type=file][accept='application/pdf']")
        assert files.count() == 2, f"expected two PDF pickers, found {files.count()}"
        files.nth(0).set_input_files(operating_pdf)
        files.nth(1).set_input_files(purchase_pdf)
        upload = self.page.get_by_role("button", name="UPLOAD DOCUMENTS")
        expect(upload).to_be_enabled(timeout=10000)
        with self.page.expect_response(lambda r: r.url.endswith("/media/pre-signed-verification-docs-bulk") and r.request.method == "PUT", timeout=30000) as info:
            upload.click()
        assert info.value.status in (200, 201), f"pre-signed URL request failed: {info.value.status}"
        self.page.wait_for_timeout(6000)   # the two files go to storage after the URLs come back
