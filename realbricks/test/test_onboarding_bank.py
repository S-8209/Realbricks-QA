"""KYC-01 to KYC-04 from "Realbricks-Web-Bank-Test-Cases.md": a user who is verified automatically gets the link-bank
page straight after onboarding, and the bank added there is saved, Primary and verified. One test for an individual and
one for an entity. Staging only; each test creates one account.

The cases for users that KYC does not verify automatically (KYC-06 to KYC-09) need such accounts and are not here.
Staging allows about 5 sign-ups per IP; the tests skip on HTTP 429. Set CLEAR_STAGING_CACHE=1 to lift the limit first.
"""
import os
import re

import pytest
import requests
from playwright.sync_api import expect

from realbricks.Configs.constants import API_BASE_URL, ONBOARDING_SUCCESS_URL, SIGN_UP_URL, TIMEOUT_LONG
from realbricks.Page.bank_page import BANK_ADDED, PaymentMethodsPage
from realbricks.Page.Entity_Sign_Up import EntitySignUp
from realbricks.Page.sign_up import SignUp
from realbricks.test_data.sign_up_data import VALID_ENTITY_SIGNUP_DETAIL, valid_sign_Up_details
from realbricks.Utils.utils import _random_email

pytestmark = [pytest.mark.regression, pytest.mark.mutating]


@pytest.fixture
def fresh_context(browser):
    if os.getenv("CLEAR_STAGING_CACHE") == "1":
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
    context = browser.new_context(viewport={"width": 1280, "height": 1000})
    page = context.new_page()
    page.set_default_timeout(60_000)
    yield page
    context.close()


def _submit_sign_up(page, sign) -> None:
    with page.expect_response(lambda r: "/auth/signup" in r.url and r.request.method == "POST") as info:
        sign.loc_button_sign_up.click()
    if info.value.status == 429:
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    assert info.value.status == 201, f"sign-up gave {info.value.status}"


def _on_link_bank_page(page) -> None:
    """KYC-01/KYC-02: the app opens the link-bank page by itself, with both choices."""
    page.wait_for_url(re.compile(r"/sign-up/linkbank"), timeout=TIMEOUT_LONG)
    expect(page.get_by_role("button", name="Connect bank")).to_be_visible(timeout=TIMEOUT_LONG)
    expect(page.get_by_text(re.compile(r"I.ll do this later"))).to_be_visible()


def _add_bank_from_link_bank_page(page) -> None:
    """KYC-03: Connect bank, then the Plaid sandbox flow."""
    page.wait_for_load_state("networkidle")   # an earlier click is ignored while the page is still loading
    for close in page.locator(".ant-notification-notice-close").all():   # a notice from the last step can cover the button
        close.click()
    page.get_by_role("button", name="Connect bank").click()
    PaymentMethodsPage(page).link_bank_from_dialog("Chase", "Plaid Checking")
    expect(page.get_by_text(BANK_ADDED)).to_be_visible(timeout=60_000)


def _bank_is_saved_primary_and_verified(page) -> None:
    """KYC-03 and KYC-04: one bank, Primary, and the API reports bank and wallet as Verified."""
    payments = PaymentMethodsPage(page).open().wait_for_banks(1)
    assert payments.numbers() == ["***0000"]
    assert payments.primary_numbers() == ["***0000"]
    token = page.evaluate("localStorage.getItem('access_token')")
    response = requests.get(f"{API_BASE_URL}/api/v1/payment/funding-sources",
                            headers={"Authorization": f"Bearer {token}"}, timeout=60)
    assert response.status_code == 200, f"{response.status_code} {response.text[:200]}"
    data = response.json()["data"]
    assert [b["bankVerificationStatus"] for b in data["banks"]] == ["Verified"]
    assert all(w["bankVerificationStatus"] == "Verified" for w in data["wallets"])


def test_kyc01_kyc03_kyc04_verified_individual_adds_a_bank_right_after_onboarding(fresh_context):
    """KYC-01, KYC-03, KYC-04 - An individual who is verified automatically lands on the link-bank page after the
    Dwolla terms; the bank added there is saved, Primary and Verified."""
    page = fresh_context
    user = {**valid_sign_Up_details, "email": _random_email("kb")}
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = SignUp(page, user)
    sign.sign_up()
    _submit_sign_up(page, sign)
    sign.email_verification()
    sign.pin_setup()
    sign.user_onboarding()
    sign.Investment_range()
    _on_link_bank_page(sign.np)
    assert sign.np.url.startswith(ONBOARDING_SUCCESS_URL.split("?")[0])
    _add_bank_from_link_bank_page(sign.np)
    _bank_is_saved_primary_and_verified(sign.np)


def test_kyc02_kyc03_kyc04_verified_entity_adds_a_bank_right_after_onboarding(fresh_context):
    """KYC-02, KYC-03, KYC-04 - Same for an Entity/Trust account."""
    page = fresh_context
    user = {**VALID_ENTITY_SIGNUP_DETAIL, "email": _random_email("ke")}
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = EntitySignUp(page, user)
    sign.select_entity_account_type()
    sign.entity_details()
    _submit_sign_up(page, sign)
    sign.email_verification()
    sign.pin_setup()
    sign.entity_kyb_upload()
    sign.entity_address()
    sign.entity_kyc()
    sign.entity_investment_and_dwolla()
    _on_link_bank_page(sign.np)
    _add_bank_from_link_bank_page(sign.np)
    _bank_is_saved_primary_and_verified(sign.np)
