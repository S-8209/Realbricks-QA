"""Entity onboarding cases N-12, N-13, N-14 and P-13 from "Realbricks-Web-SignUp-Test-Cases.md". Staging only.

One new entity account is created per run and walked through onboarding, so the tests depend on file order:
upload rejections (N-13, N-14), then the PDF upload that advances the account (P-13), then the EIN field (N-12).
Run the whole file. Accounts must never be deleted by hand.

Set CLEAR_STAGING_CACHE=1 to lift the sign-up rate limit first. It clears the whole shared backend cache.
"""
import os
import re

import pytest
import requests
from playwright.sync_api import expect

from realbricks.Configs.constants import API_BASE_URL, BASE_URL, SIGN_UP_URL, TIMEOUT_LONG
from realbricks.Page.sign_up import EntitySignUp
from realbricks.test_data.sign_up_data import VALID_ENTITY_SIGNUP_DETAIL
from realbricks.Utils.utils import _random_email

pytestmark = [pytest.mark.regression, pytest.mark.mutating]

TYPE_ERROR = "Only JPEG, JPG, PNG, and PDF files are allowed."
SIZE_ERROR = "File size should be between 1KB and 10MB."
EIN_ERROR = "Please enter a valid EIN in the format XX-XXXXXXX."

MINIMAL_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
               b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


def _pdf(size: int) -> bytes:
    return MINIMAL_PDF + b"%" + b"x" * (size - len(MINIMAL_PDF) - 1)


@pytest.fixture(scope="module")
def onboarding(browser):
    """A new, verified entity account with a PIN, on the Entity documentation step."""
    if os.getenv("CLEAR_STAGING_CACHE") == "1":
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
    context = browser.new_context(viewport={"width": 1280, "height": 1100})
    page = context.new_page()
    sign = EntitySignUp(page, {**VALID_ENTITY_SIGNUP_DETAIL, "email": _random_email("en")})
    page.goto(SIGN_UP_URL)
    sign.select_entity_account_type()
    sign.entity_details()
    with page.expect_response(lambda r: "/auth/signup" in r.url and r.request.method == "POST") as info:
        sign.loc_button_sign_up.click()
    if info.value.status == 429:
        context.close()
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    assert info.value.status == 201, f"entity sign-up gave {info.value.status}"
    sign.email_verification()
    sign.pin_setup()
    expect(page.get_by_role("heading", name="Entity documentation")).to_be_visible(timeout=TIMEOUT_LONG)
    yield sign
    context.close()


def _choose_file(sign: EntitySignUp, name: str, mime: str, content: bytes) -> None:
    page = sign.np
    page.goto(f"{BASE_URL}/sign-up/verification")   # fresh upload box for each file
    expect(page.get_by_role("heading", name="Entity documentation")).to_be_visible(timeout=TIMEOUT_LONG)
    selector = page.locator(".ant-select-selector").first
    if "Articles of Incorporation" not in selector.inner_text():
        selector.click()
        page.get_by_title("Articles of Incorporation", exact=True).click()
    page.locator("input[type=file]").set_input_files({"name": name, "mimeType": mime, "buffer": content})


def _assert_rejected(sign: EntitySignUp, message: str) -> None:
    expect(sign.np.get_by_text(message)).to_be_visible()
    expect(sign.np.get_by_role("button", name="Continue")).to_be_disabled()


@pytest.mark.parametrize("name, mime, content, message", [
    pytest.param("tool.exe", "application/octet-stream", b"MZ" * 1024, TYPE_ERROR, id="exe"),
    pytest.param("docs.zip", "application/zip", b"PK\x03\x04" * 512, TYPE_ERROR, id="zip"),
    pytest.param("empty.pdf", "application/pdf", b"", SIZE_ERROR, id="0-byte"),
])
def test_n13_unsupported_document_is_rejected(onboarding, name, mime, content, message):
    """N-13 - .exe, .zip and 0-byte files are rejected with a clear message."""
    _choose_file(onboarding, name, mime, content)
    _assert_rejected(onboarding, message)


def test_n14_oversized_document_is_rejected(onboarding):
    """N-14 - A file over the 10MB limit shown on the page is rejected."""
    _choose_file(onboarding, "big.pdf", "application/pdf", _pdf(11 * 1024 * 1024))
    _assert_rejected(onboarding, SIZE_ERROR)


def test_p13_pdf_document_is_accepted(onboarding):
    """P-13 - A PDF is uploaded and onboarding moves to the next step."""
    page = onboarding.np
    _choose_file(onboarding, "articles.pdf", "application/pdf", _pdf(5 * 1024))
    proceed = page.get_by_role("button", name="Continue")
    expect(proceed).to_be_enabled()
    with page.expect_response(lambda r: "/EntityDocs/" in r.url and r.request.method == "PUT",
                              timeout=TIMEOUT_LONG) as upload:
        proceed.click()
    assert upload.value.ok, f"document upload gave {upload.value.status}"
    expect(page.locator("#entityAddress")).to_be_visible(timeout=TIMEOUT_LONG)


@pytest.fixture(scope="module")
def ein_step(onboarding):
    """Fill the address step, then every identity field except EIN. Needs P-13 to have passed."""
    page, user = onboarding.np, onboarding.u
    expect(page.locator("#entityAddress")).to_be_visible(timeout=TIMEOUT_LONG)
    page.locator("#address").fill(user["residential_address"])
    page.locator("#city").fill(user["city"])
    onboarding.select_dropdown_option_on(page, trigger_locator=page.locator(".ant-select-selector").first,
                                         option_text=user["state"])
    page.locator("#zipCode").fill(user["zip"])
    page.locator("#stepTwoForm_sameAsResidential").check()
    onboarding.click_continue(page)
    expect(page.locator("#ein")).to_be_visible(timeout=TIMEOUT_LONG)
    for field, value in (("ssn", "111-22-3333"), ("month", "02"), ("day", "28"), ("year", "1975")):
        page.locator(f"#{field}").press_sequentially(value)
    return page


@pytest.mark.parametrize("typed", ["12345", "ABCDEFGHI", "12-34567890"])
def test_n12_invalid_ein_is_not_accepted(ein_step, typed):
    """N-12 - An invalid EIN either shows the format error and blocks Continue, or cannot be entered at all.

    On staging the field drops letters and extra digits as they are typed, so only '12345' shows an error."""
    field = ein_step.locator("#ein")
    field.fill("")
    field.press_sequentially(typed, delay=30)
    ein_step.locator("#year").click()
    ein_step.wait_for_timeout(1000)
    kept = field.input_value()
    if kept == "" or (kept != typed and re.fullmatch(r"\d{2}-\d{7}", kept)):
        return   # the field refused the invalid characters
    expect(ein_step.get_by_text(EIN_ERROR)).to_be_visible()
    expect(ein_step.get_by_role("button", name="Continue")).to_be_disabled()
