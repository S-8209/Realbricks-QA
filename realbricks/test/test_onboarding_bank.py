"""KYC-01 to KYC-04 from "Realbricks-Web-Bank-Test-Cases.md": a user who is verified automatically gets the link-bank
page straight after onboarding, and the bank added there is saved, Primary and verified. One test for an individual and
one for an entity. Staging only; each test creates one account.

The cases for users that KYC does not verify automatically (KYC-06 to KYC-09) need such accounts and are not here.
Staging allows about 5 sign-ups per IP; the tests skip on HTTP 429. Set CLEAR_STAGING_CACHE=1 to lift the limit first.
"""

import pytest
import requests

from realbricks.Configs.constants import API_BASE_URL, ONBOARDING_SUCCESS_URL, SIGN_UP_URL
from realbricks.Page.bank_page import PaymentMethodsPage
from realbricks.Page.Entity_Sign_Up import EntitySignUp
from realbricks.test_data.sign_up_data import VALID_ENTITY_SIGNUP_DETAIL, valid_sign_Up_details
from realbricks.Utils.onboarding_helpers import (add_bank_from_link_bank_page, on_link_bank_page, sign_up_individual,
                                                  submit_sign_up)
from realbricks.Utils.utils import _random_email

pytestmark = [pytest.mark.regression, pytest.mark.mutating]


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
    sign = sign_up_individual(page, user)
    on_link_bank_page(sign.np)
    assert sign.np.url.startswith(ONBOARDING_SUCCESS_URL.split("?")[0])
    add_bank_from_link_bank_page(sign.np)
    _bank_is_saved_primary_and_verified(sign.np)


def test_kyc02_kyc03_kyc04_verified_entity_adds_a_bank_right_after_onboarding(fresh_context):
    """KYC-02, KYC-03, KYC-04 - Same for an Entity/Trust account."""
    page = fresh_context
    user = {**VALID_ENTITY_SIGNUP_DETAIL, "email": _random_email("ke")}
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = EntitySignUp(page, user)
    sign.select_entity_account_type()
    sign.entity_details()
    submit_sign_up(page, sign)
    sign.email_verification()
    sign.pin_setup()
    sign.entity_kyb_upload()
    sign.entity_address()
    sign.entity_kyc()
    sign.entity_investment_and_dwolla()
    on_link_bank_page(sign.np)
    add_bank_from_link_bank_page(sign.np)
    _bank_is_saved_primary_and_verified(sign.np)
