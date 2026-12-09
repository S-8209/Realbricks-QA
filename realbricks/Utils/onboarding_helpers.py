"""Steps shared by the sign-up, bank and end-to-end tests: submitting the sign-up form, finishing an individual's
onboarding, and linking a bank from the link-bank page."""
import re

import pytest
from playwright.sync_api import Page, expect

from realbricks.Configs.constants import SIGN_UP_URL, TIMEOUT_LONG
from realbricks.Page.bank_page import BANK_ADDED, PaymentMethodsPage
from realbricks.Page.sign_up import SignUp


def submit_sign_up(page: Page, sign) -> None:
    """Submit the sign-up form; skip the test when staging's sign-up rate limit (HTTP 429) is active."""
    with page.expect_response(lambda r: "/auth/signup" in r.url and r.request.method == "POST") as info:
        sign.loc_button_sign_up.click()
    if info.value.status == 429:
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    assert info.value.status == 201, f"sign-up gave {info.value.status}"


def sign_up_individual(page: Page, user: dict) -> SignUp:
    """Sign up an individual and finish onboarding. Returns the SignUp page object; its `.np` is the page the
    app continues on (the link-bank page for a user who is verified automatically)."""
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = SignUp(page, user)
    sign.sign_up()
    submit_sign_up(page, sign)
    sign.email_verification()
    sign.pin_setup()
    sign.user_onboarding()
    sign.Investment_range()
    return sign


def on_link_bank_page(page: Page) -> None:
    """KYC-01/KYC-02: the app opens the link-bank page by itself, with both choices."""
    page.wait_for_url(re.compile(r"/sign-up/linkbank"), timeout=TIMEOUT_LONG)
    expect(page.get_by_role("button", name="Connect bank")).to_be_visible(timeout=TIMEOUT_LONG)
    expect(page.get_by_text(re.compile(r"I.ll do this later"))).to_be_visible()


def add_bank_from_link_bank_page(page: Page) -> None:
    """KYC-03: Connect bank, then the Plaid sandbox flow."""
    page.wait_for_load_state("networkidle")   # an earlier click is ignored while the page is still loading
    for close in page.locator(".ant-notification-notice-close").all():   # a notice from the last step can cover the button
        close.click()
    page.get_by_role("button", name="Connect bank").click()
    PaymentMethodsPage(page).link_bank_from_dialog("Chase", "Plaid Checking")
    expect(page.get_by_text(BANK_ADDED)).to_be_visible(timeout=60_000)
