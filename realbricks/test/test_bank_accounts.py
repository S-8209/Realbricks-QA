"""Bank cases from "Realbricks-Web-Bank-Test-Cases.md" that need no backdating. Test names carry the case id. Staging only.

One new individual account (no bank) is created per run and walked through the cases in file order, so run the whole
file: Buy Now without a bank, adding the first bank, a duplicate, a second bank, the row menus, the Primary rule, the
60-day rule on a new bank and Make primary. Cases that need a bank older than 60 days (WAIT-02 to WAIT-04, DEL-02,
PRI-05) are not here.

The last section calls the bank API directly (list, delete, make primary) with the same account's token.

Staging allows about 5 sign-ups per IP; the fixture skips on HTTP 429. Set CLEAR_STAGING_CACHE=1 to lift the limit first
(it clears the shared backend cache); a run selected with -m smoke does this by itself.

Smoke: BUY-02 and ADD-02 (they add the two banks the API cases need), SEC-01, SEC-02 and WAIT-05. Accounts must never be deleted by hand.
"""
import os
import re

import pytest
import requests
from playwright.sync_api import expect

from realbricks.Configs.constants import API_BASE_URL, BASE_URL, INITIAL_MARKETPLACE_URL, QA_USER, SIGN_UP_URL, TIMEOUT_LONG
from realbricks.Page.bank_page import (BANK_ADDED, DELETE_OPTION, MAKE_PRIMARY_OPTION, TOO_EARLY_TO_DELETE,
                                       PaymentMethodsPage)
from realbricks.Page.initial_buy_flow import BuyFlow
from realbricks.Page.login_flow import login_User
from realbricks.Page.sign_up import SignUp
from realbricks.test_data.sign_up_data import valid_sign_Up_details
from realbricks.Utils.utils import _random_email

pytestmark = [pytest.mark.regression, pytest.mark.mutating]

ADD_BANK_DIALOG = "Realbricks uses Plaid to link your bank"
CHASE, BANK_OF_AMERICA = "0000", "1111"      # Plaid sandbox: Plaid Checking ends 0000, Plaid Saving ends 1111


@pytest.fixture(scope="module")
def bank_user(browser, request):
    """A new, onboarded individual account with no bank, on the marketplace page."""
    # A smoke run sends several sign-ups in a row, so lift the sign-up limit first, as the sign-up smoke tests do
    if os.getenv("CLEAR_STAGING_CACHE") == "1" or "smoke" in (request.config.getoption("-m") or ""):
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
    context = browser.new_context(viewport={"width": 1280, "height": 1000})
    page = context.new_page()
    page.set_default_timeout(60_000)
    user = {**valid_sign_Up_details, "email": _random_email("bk")}
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = SignUp(page, user)
    sign.sign_up()
    with page.expect_response(lambda r: "/auth/signup" in r.url and r.request.method == "POST") as info:
        sign.loc_button_sign_up.click()
    if info.value.status == 429:
        context.close()
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    assert info.value.status == 201, f"sign-up gave {info.value.status}"
    sign.email_verification()
    sign.pin_setup()
    sign.user_onboarding()
    sign.Investment_range()
    sign.skip_add_bank()
    expect(sign.np).to_have_url(INITIAL_MARKETPLACE_URL, timeout=TIMEOUT_LONG)
    yield sign.np
    context.close()


@pytest.fixture
def payments(bank_user) -> PaymentMethodsPage:
    return PaymentMethodsPage(bank_user).open()


def _buy_now_with_pin(page) -> None:
    page.goto(BASE_URL, wait_until="domcontentloaded", timeout=120_000)
    page.get_by_role("button", name="Buy now").first.click(timeout=90_000)
    BuyFlow(page).fill_pin(page, "0000")


def _delete(payments: PaymentMethodsPage, last_four: str) -> None:
    payments.choose(last_four, DELETE_OPTION)
    payments.confirm_if_asked()


# ── No bank yet ───────────────────────────────────────────────────────────────

def test_buy01_buy_now_without_a_bank_opens_the_add_bank_dialog(bank_user):
    """BUY-01 - Buy Now (after the PIN) with no bank opens the add-bank dialog and no order is started."""
    _buy_now_with_pin(bank_user)
    expect(bank_user.get_by_text(ADD_BANK_DIALOG)).to_be_visible(timeout=30_000)
    expect(bank_user.get_by_role("button", name="Place order")).to_have_count(0)


def test_buy04_closing_the_dialog_adds_no_bank(bank_user):
    """BUY-04 and PM-04 - Closing the add-bank dialog adds nothing; Payment Methods shows no bank and an Add new link."""
    _buy_now_with_pin(bank_user)
    expect(bank_user.get_by_text(ADD_BANK_DIALOG)).to_be_visible(timeout=30_000)
    PaymentMethodsPage(bank_user).close_add_bank_dialog()
    expect(bank_user.get_by_text(ADD_BANK_DIALOG)).to_be_hidden()
    payments = PaymentMethodsPage(bank_user).open()
    payments.page.wait_for_timeout(4000)   # the list loads after the heading
    assert payments.numbers() == []
    expect(payments.add_new).to_be_visible()


@pytest.mark.smoke
def test_buy02_first_bank_added_from_buy_now_is_primary(bank_user):
    """BUY-02, BNK-03, PRI-03 - A bank added from the Buy Now dialog is saved and is the Primary bank."""
    _buy_now_with_pin(bank_user)
    expect(bank_user.get_by_text(ADD_BANK_DIALOG)).to_be_visible(timeout=30_000)
    PaymentMethodsPage(bank_user).link_bank_from_dialog("Chase", "Plaid Checking")
    expect(bank_user.get_by_text(BANK_ADDED)).to_be_visible(timeout=60_000)
    payments = PaymentMethodsPage(bank_user).open()
    expect(payments.rows).to_have_count(1, timeout=30_000)
    assert payments.numbers() == [f"***{CHASE}"]
    assert payments.primary_numbers() == [f"***{CHASE}"]
    expect(payments.row(CHASE)).to_contain_text("Chase")


# ── One bank ──────────────────────────────────────────────────────────────────

def test_pm03_bank_row_shows_name_and_last_four_only(payments):
    """PM-03 - The row shows the bank name and last four digits, never a full account number."""
    row = payments.row(CHASE)
    expect(row).to_contain_text("Chase")
    assert re.fullmatch(r"\*{3}\d{4}", row.locator(".payment-item__number").inner_text().strip())


def test_pri07_single_bank_menu_offers_only_delete(payments):
    """DEL-01 and PRI-07 - With one bank the menu has Delete linked account and no Make primary option."""
    payments.open_menu(CHASE)
    assert payments.option_visible(DELETE_OPTION)
    assert not payments.option_visible(MAKE_PRIMARY_OPTION)
    payments.close_menu()


def test_del10_the_only_bank_cannot_be_deleted(payments, record_property):
    """DEL-10 - Deleting the only bank does nothing: the bank is still listed. The message shown is recorded."""
    _delete(payments, CHASE)
    payments.page.wait_for_timeout(3000)
    record_property("message_shown", " | ".join(t.strip() for t in payments.notifications.all_inner_texts()))
    payments.open().wait_for_banks(1)
    assert payments.numbers() == [f"***{CHASE}"]


def test_add03_same_account_cannot_be_added_twice(payments):
    """ADD-03 - Linking the same account again is refused with "Bank already exists." and no second row appears."""
    payments.add_bank("Chase", "Plaid Checking")
    expect(payments.page.get_by_text("Bank already exists.")).to_be_visible(timeout=60_000)
    payments.open().wait_for_banks(1)
    assert payments.numbers() == [f"***{CHASE}"]


# ── Two banks ─────────────────────────────────────────────────────────────────

@pytest.mark.smoke
def test_add02_second_bank_is_added_and_first_stays_primary(payments):
    """ADD-02 - A second bank is listed and the first one stays Primary."""
    payments.add_bank("Bank of America", "Plaid Saving")
    expect(payments.page.get_by_text(BANK_ADDED)).to_be_visible(timeout=60_000)
    payments.open().wait_for_banks(2)
    assert sorted(payments.numbers()) == sorted([f"***{CHASE}", f"***{BANK_OF_AMERICA}"])
    assert payments.primary_numbers() == [f"***{CHASE}"]


def test_del01_row_menus_with_two_banks(payments):
    """DEL-01 - Primary row: Delete only. Other row: Make primary payment method and Delete."""
    payments.open_menu(CHASE)
    assert payments.option_visible(DELETE_OPTION)
    assert not payments.option_visible(MAKE_PRIMARY_OPTION)
    payments.close_menu()
    payments.open_menu(BANK_OF_AMERICA)
    assert payments.option_visible(DELETE_OPTION)
    assert payments.option_visible(MAKE_PRIMARY_OPTION)
    payments.close_menu()


def test_pri01_primary_bank_cannot_be_deleted(payments, record_property):
    """PRI-01 - Deleting the Primary bank does nothing. The message shown is recorded."""
    _delete(payments, CHASE)
    payments.page.wait_for_timeout(3000)
    record_property("message_shown", " | ".join(t.strip() for t in payments.notifications.all_inner_texts()))
    payments.open().wait_for_banks(2)
    assert f"***{CHASE}" in payments.numbers()
    assert payments.primary_numbers() == [f"***{CHASE}"]


def test_wait01_a_new_bank_cannot_be_deleted_within_60_days(payments):
    """WAIT-01 - A non-primary bank added today cannot be deleted; the 60-day message is shown."""
    _delete(payments, BANK_OF_AMERICA)
    expect(payments.page.get_by_text(TOO_EARLY_TO_DELETE)).to_be_visible(timeout=15_000)
    payments.open().wait_for_banks(2)
    assert f"***{BANK_OF_AMERICA}" in payments.numbers()


def test_pri04_make_primary_moves_the_primary_tag(payments):
    """PRI-04 - Make primary payment method on the second bank moves the Primary tag to it, and only to it."""
    payments.choose(BANK_OF_AMERICA, MAKE_PRIMARY_OPTION)
    payments.confirm_if_asked()
    expect(payments.row(BANK_OF_AMERICA)).to_have_class(re.compile(r"\bprimary\b"), timeout=30_000)
    payments.open().wait_for_banks(2)
    assert payments.primary_numbers() == [f"***{BANK_OF_AMERICA}"]


def test_wait08_old_primary_under_60_days_is_still_blocked_after_make_primary(payments):
    """WAIT-08 - After Make primary, the former Primary bank is no longer Primary but is under 60 days old, so deleting
    it is blocked by the 60-day rule."""
    _delete(payments, CHASE)
    expect(payments.page.get_by_text(TOO_EARLY_TO_DELETE)).to_be_visible(timeout=15_000)
    payments.open().wait_for_banks(2)
    assert f"***{CHASE}" in payments.numbers()


def test_buy05_buy_now_with_a_bank_does_not_ask_to_add_one(bank_user):
    """BUY-05 - With a bank on file, Buy Now (after the PIN) does not open the add-bank dialog."""
    _buy_now_with_pin(bank_user)
    bank_user.wait_for_timeout(8000)
    expect(bank_user.get_by_text(ADD_BANK_DIALOG)).to_have_count(0)


# ── Bank API (same account, same state: two banks, both under 60 days old, the second one Primary) ─────────────────

FUNDING_SOURCES = "/api/v1/payment/funding-sources"
DELETE_BANK = "/api/v1/payment/{id}"
SET_PRIMARY = "/api/v1/payment/set-primary/{id}"
ADD_BANK = "/api/v1/user/bank-funding-source"


def _call(method: str, path: str, token: str = None, **kwargs) -> requests.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.request(method, f"{API_BASE_URL}{path}", headers=headers, timeout=60, **kwargs)


def _banks(token: str) -> list:
    response = _call("GET", FUNDING_SOURCES, token)
    assert response.status_code == 200, f"bank list gave {response.status_code}: {response.text[:200]}"
    return response.json()["data"]["banks"]


@pytest.fixture(scope="module")
def owner_token(bank_user) -> str:
    token = bank_user.evaluate("localStorage.getItem('access_token')")
    assert token, "no access_token in the browser after login"
    return token


@pytest.fixture(scope="module")
def other_user_token(browser) -> str:
    """A full access token for a second, existing user. The API login only returns a temporary token for accounts that
    have a PIN, so log in through the page like the other tests do."""
    context = browser.new_context()
    page = context.new_page()
    try:
        login = login_User(page, QA_USER)
        login.Open()
        login.Login()
        login.login_button()
        login.OTP()
        page.wait_for_function("() => !!localStorage.getItem('access_token')", timeout=60_000)
        yield page.evaluate("localStorage.getItem('access_token')")
    finally:
        context.close()


def _bank(token: str, last_four: str) -> dict:
    return next(b for b in _banks(token) if b["lastFourDigit"] == last_four)


@pytest.mark.smoke
def test_sec01_bank_api_refuses_requests_without_a_token(owner_token):
    """SEC-01 - The bank list, delete, make-primary and add endpoints refuse a request with no token and return no data."""
    bank_id = _bank(owner_token, CHASE)["id"]
    for method, path in (("GET", FUNDING_SOURCES), ("DELETE", DELETE_BANK.format(id=bank_id)),
                         ("PUT", SET_PRIMARY.format(id=bank_id)), ("POST", ADD_BANK)):
        response = _call(method, path, json={} if method in ("POST", "PUT") else None)
        assert response.status_code in (401, 403), f"{method} {path} without a token gave {response.status_code}"
        assert "lastFourDigit" not in response.text
    assert len(_banks(owner_token)) == 2


@pytest.mark.smoke
def test_sec02_another_user_cannot_see_or_change_these_banks(owner_token, other_user_token):
    """SEC-02, DEL-07 - A second user's list does not include this user's banks, and delete and make-primary on this
    user's bank IDs are refused (any error status) and change nothing."""
    before = _banks(owner_token)
    assert not {b["id"] for b in before} & {b["id"] for b in _banks(other_user_token)}, (
        "another user's bank list contains these banks")
    for bank in before:
        for method, path in (("DELETE", DELETE_BANK.format(id=bank["id"])), ("PUT", SET_PRIMARY.format(id=bank["id"]))):
            response = _call(method, path, other_user_token)
            assert response.status_code >= 400, f"{method} {path} as another user gave {response.status_code}"
    after = _banks(owner_token)
    assert [(b["id"], b["isPrimarySource"]) for b in after] == [(b["id"], b["isPrimarySource"]) for b in before]


@pytest.mark.parametrize("method, template", [("DELETE", DELETE_BANK), ("PUT", SET_PRIMARY)])
def test_sec02b_another_users_bank_id_gives_a_client_error_not_a_server_error(owner_token, other_user_token, method,
                                                                              template):
    """SEC-02, SEC-04 - Delete or make-primary on another user's bank gives a 4xx (403 or 404), not a 5xx."""
    bank_id = _banks(owner_token)[0]["id"]
    response = _call(method, template.format(id=bank_id), other_user_token)
    assert 400 <= response.status_code < 500, f"{method} on another user's bank gave {response.status_code}: " \
                                              f"{response.text[:150]}"


def test_pri02_primary_bank_is_not_deleted_by_a_direct_request(owner_token, record_property):
    """PRI-02 - A direct delete of the Primary bank is refused and the bank stays Primary. Both banks here are under 60
    days old, so the 60-day rule would also refuse it: the message is recorded to show which rule answered."""
    primary = next(b for b in _banks(owner_token) if b["isPrimarySource"])
    response = _call("DELETE", DELETE_BANK.format(id=primary["id"]), owner_token)
    record_property("message_shown", response.json().get("message"))
    assert 400 <= response.status_code < 500, f"{response.status_code} {response.text[:200]}"
    still = next(b for b in _banks(owner_token) if b["id"] == primary["id"])
    assert still["isPrimarySource"] is True


@pytest.mark.smoke
def test_wait05_server_refuses_to_delete_a_bank_under_60_days_old(owner_token):
    """WAIT-05 - A direct delete of a non-primary bank added today gives 400 with the 60-day message; the bank stays."""
    other = next(b for b in _banks(owner_token) if not b["isPrimarySource"])
    response = _call("DELETE", DELETE_BANK.format(id=other["id"]), owner_token)
    assert response.status_code == 400, f"{response.status_code} {response.text[:200]}"
    assert response.json()["message"] == TOO_EARLY_TO_DELETE
    assert other["id"] in {b["id"] for b in _banks(owner_token)}


@pytest.mark.parametrize("method, path", [
    pytest.param("DELETE", DELETE_BANK.format(id=999999999), id="delete-unknown-id"),
    pytest.param("PUT", SET_PRIMARY.format(id=999999999), id="make-primary-unknown-id"),
    pytest.param("DELETE", DELETE_BANK.format(id="abc"), id="delete-non-numeric-id"),
])
def test_sec04_unknown_bank_id_gives_a_client_error_not_a_server_error(owner_token, method, path):
    """SEC-04 - Deleting or promoting a bank ID that does not exist, or is not a number, gives a 4xx, never a 5xx."""
    response = _call(method, path, owner_token)
    assert 400 <= response.status_code < 500, f"{method} {path} gave {response.status_code}: {response.text[:150]}"


def test_sec03_bank_list_exposes_only_the_last_four_digits(owner_token):
    """SEC-03 - The bank list response carries no full account number, routing number or token."""
    response = _call("GET", FUNDING_SOURCES, owner_token)
    for bank in response.json()["data"]["banks"]:
        assert re.fullmatch(r"\d{4}", bank["lastFourDigit"])
        leaked = [key for key in bank if re.search(r"account.?number|routing|token|plaid|funding.?source.?id", key, re.I)]
        assert not leaked, f"bank object has sensitive field(s): {leaked}"


def test_pri04_api_make_primary_is_refused_for_the_current_primary_or_is_harmless(owner_token):
    """PRI-04 - Make primary on a bank that is already Primary does not change which bank is Primary."""
    primary = next(b for b in _banks(owner_token) if b["isPrimarySource"])
    response = _call("PUT", SET_PRIMARY.format(id=primary["id"]), owner_token)
    assert response.status_code < 500, f"{response.status_code} {response.text[:200]}"
    banks = _banks(owner_token)
    assert [b["id"] for b in banks if b["isPrimarySource"]] == [primary["id"]]
