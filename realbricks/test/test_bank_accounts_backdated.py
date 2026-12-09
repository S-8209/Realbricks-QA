"""Bank cases that need a bank older than 60 days: WAIT-02, WAIT-03, WAIT-04, DEL-02 (with DEL-04) and PRI-05, from
"Realbricks-Web-Bank-Test-Cases.md". Staging only.

The 60-day rule is checked against the bank's createdAt, so each test moves that date back in the database
(DBConnector.backdate_bank: one row, @yopmail.com accounts only) and then deletes the bank in the app.

What the app does with an eligible delete (found while writing these): after the confirmation the bank is NOT removed.
It records a delete request (deleteRequestedAt set, isDeleteApproved false, deletedAt empty) that waits for approval, the
bank stays in the list, and a bank with a pending request cannot be made Primary. The case document expects an immediate
removal with deletedAt set; these tests check what happens now and record the difference.

Two new individual accounts are created per run: the first for WAIT-02 to WAIT-04 and DEL-02 (the file's cases run in
order on it), the second for PRI-05. Each starts with Chase (Primary) and Bank of America.
"""
import re
import time

import pytest
import requests
from playwright.sync_api import expect

from realbricks.Configs.constants import API_BASE_URL
from realbricks.Page.bank_page import BANK_ADDED, MAKE_PRIMARY_OPTION, TOO_EARLY_TO_DELETE, PaymentMethodsPage
from realbricks.Utils.bank_helpers import BANK_OF_AMERICA, BANKS, CHASE, banks_via_api, delete_bank

pytestmark = [pytest.mark.regression, pytest.mark.mutating]


def _email(bank_user) -> str:
    return bank_user.test_email


def _ensure_bank(payments, last_four: str) -> None:
    """Link this Plaid account again if the user does not have it (a delete earlier in the file removed it)."""
    payments.open()
    try:   # the rows load after the heading: give them a moment, or an empty list would look like a missing bank
        expect(payments.rows.first).to_be_visible(timeout=10_000)
    except AssertionError:
        pass   # a user with no bank has no rows
    count = len(payments.numbers())
    if f"***{last_four}" in payments.numbers():
        return
    bank, account = BANKS[last_four]
    payments.add_bank(bank, account)
    expect(payments.page.get_by_text(BANK_ADDED)).to_be_visible(timeout=60_000)
    payments.open().wait_for_banks(count + 1)


def _link_both_banks(page):
    payments = PaymentMethodsPage(page).open()
    for last_four in (CHASE, BANK_OF_AMERICA):
        _ensure_bank(payments, last_four)
    assert payments.open().wait_for_banks(2).primary_numbers() == [f"***{CHASE}"]
    return page


@pytest.fixture(scope="module")
def two_banks(bank_user):
    """Chase (Primary) and Bank of America on a new account."""
    return _link_both_banks(bank_user)


@pytest.fixture(scope="module")
def two_banks_for_pri05(second_bank_user):
    return _link_both_banks(second_bank_user)


def _token(page) -> str:
    return page.evaluate("localStorage.getItem('access_token')")


def _bank_row_after_delete(db, email: str, last_four: str, timeout_s: int = 20) -> dict:
    """The newest row for this bank; waits for the delete request, which is saved a moment after the confirmation."""
    deadline = time.time() + timeout_s
    while True:
        row = db.bank_rows(email, last_four)[0]
        if row["deleteRequestedAt"] or row["deletedAt"] or time.time() > deadline:
            return row
        time.sleep(2)


def _blocked_by_the_60_day_rule(payments) -> bool:
    """After a delete attempt: True if the red 60-day message appears."""
    try:
        expect(payments.page.get_by_text(TOO_EARLY_TO_DELETE)).to_be_visible(timeout=10_000)
        return True
    except AssertionError:
        return False


def test_wait02_day_59_the_bank_still_cannot_be_deleted(two_banks, payments, db_client):
    """WAIT-02 - A non-primary bank added 59 days ago is blocked with the 60-day message, in the app and on the server."""
    db_client.backdate_bank(_email(two_banks), BANK_OF_AMERICA, "59 days")
    payments.open().wait_for_banks(2)
    delete_bank(payments, BANK_OF_AMERICA)
    assert _blocked_by_the_60_day_rule(payments), "no 60-day message at day 59"
    payments.open().wait_for_banks(2)
    assert f"***{BANK_OF_AMERICA}" in payments.numbers()

    other = next(b for b in banks_via_api(_token(two_banks)) if b["lastFourDigit"] == BANK_OF_AMERICA)
    response = requests.delete(f"{API_BASE_URL}/api/v1/payment/{other['id']}",
                               headers={"Authorization": f"Bearer {_token(two_banks)}"}, timeout=60)
    assert response.status_code == 400 and response.json()["message"] == TOO_EARLY_TO_DELETE, response.text[:200]
    assert not db_client.bank_rows(_email(two_banks), BANK_OF_AMERICA)[0]["deletedAt"]


def test_wait03_day_60_boundary(two_banks, payments, db_client, record_property):
    """WAIT-03 - A bank added exactly 60 days ago. The case says to confirm the boundary: the result is recorded
    (property `day_60`) and checked for consistency: blocked with the message and no request, or accepted and a request recorded."""
    db_client.backdate_bank(_email(two_banks), BANK_OF_AMERICA, "60 days")
    payments.open().wait_for_banks(2)
    delete_bank(payments, BANK_OF_AMERICA)
    blocked = _blocked_by_the_60_day_rule(payments)
    row = db_client.bank_rows(_email(two_banks), BANK_OF_AMERICA)[0] if blocked else \
        _bank_row_after_delete(db_client, _email(two_banks), BANK_OF_AMERICA)
    if blocked:
        record_property("day_60", "blocked (deletion is accepted from day 61)")
        assert not row["deleteRequestedAt"], "the app showed the 60-day message but recorded a delete request"
    else:
        record_property("day_60", "accepted (deletion is accepted from day 60)")
        assert row["deleteRequestedAt"], "no 60-day message, but no delete request was recorded either"


def test_wait04_del02_day_61_delete_is_accepted_after_confirming(two_banks, payments, db_client, record_property):
    """WAIT-04, DEL-02 - A non-primary bank added 61 days ago, with two banks on file: Delete linked account shows a
    confirmation and is not blocked by the 60-day rule. The app then records a delete request for approval; the case
    document expects the bank to be removed with deletedAt set, which does not happen (see the module note)."""
    db_client.backdate_bank(_email(two_banks), BANK_OF_AMERICA, "61 days")
    payments.open().wait_for_banks(2)
    asked = delete_bank(payments, BANK_OF_AMERICA)
    assert asked, "DEL-02: no confirmation was shown before deleting"
    notices = " | ".join(payments.notifications.all_inner_texts())
    record_property("notification_after_confirm", notices)
    assert TOO_EARLY_TO_DELETE not in notices and not payments.page.get_by_text(TOO_EARLY_TO_DELETE).is_visible(), \
        "WAIT-04: blocked at day 61"

    row = _bank_row_after_delete(db_client, _email(two_banks), BANK_OF_AMERICA)
    assert row["deleteRequestedAt"], "no delete request was recorded"
    record_property("delete_result", f"request queued (isDeleteApproved={row['isDeleteApproved']}, deletedAt={row['deletedAt']})")
    assert row["isDeleteApproved"] is False and not row["deletedAt"]
    payments.open().wait_for_banks(2)
    assert payments.primary_numbers() == [f"***{CHASE}"], "the Primary bank changed"


def test_del09_bank_with_a_pending_delete_cannot_be_made_primary(two_banks, payments):
    """New (not in the document) - After the delete request in DEL-02, Make primary on that bank is refused with a
    message and the Primary tag stays on Chase."""
    payments.open().wait_for_banks(2)
    payments.choose(BANK_OF_AMERICA, MAKE_PRIMARY_OPTION)
    payments.confirm_if_asked()
    expect(payments.page.get_by_text("requested for deletion, cannot set to primary")).to_be_visible(timeout=15_000)
    payments.open().wait_for_banks(2)
    assert payments.primary_numbers() == [f"***{CHASE}"]


def test_pri05_old_primary_delete_is_accepted_after_making_another_primary(two_banks_for_pri05, db_client, record_property):
    """PRI-05 - After Make primary moves the tag to the second bank, deleting the former Primary bank (more than 60 days
    old) is accepted: no Primary or 60-day block, and a delete request is recorded for it (see the module note)."""
    page = two_banks_for_pri05
    payments = PaymentMethodsPage(page).open().wait_for_banks(2)
    payments.choose(BANK_OF_AMERICA, MAKE_PRIMARY_OPTION)
    payments.confirm_if_asked()
    expect(payments.row(BANK_OF_AMERICA)).to_have_class(re.compile(r"\bprimary\b"), timeout=30_000)
    payments.open().wait_for_banks(2)
    assert payments.primary_numbers() == [f"***{BANK_OF_AMERICA}"]

    db_client.backdate_bank(_email(page), CHASE, "61 days")
    payments.open().wait_for_banks(2)
    asked = delete_bank(payments, CHASE)
    notices = " | ".join(payments.notifications.all_inner_texts())
    record_property("notification_after_confirm", notices)
    assert TOO_EARLY_TO_DELETE not in notices and not payments.page.get_by_text(TOO_EARLY_TO_DELETE).is_visible(), \
        "the old Primary was blocked by the 60-day rule"
    row = _bank_row_after_delete(db_client, _email(page), CHASE)
    assert row["deleteRequestedAt"], f"no delete request recorded (confirmation shown: {asked})"
    record_property("delete_result", f"request queued (isDeleteApproved={row['isDeleteApproved']}, deletedAt={row['deletedAt']})")
    payments.open().wait_for_banks(2)
    assert payments.primary_numbers() == [f"***{BANK_OF_AMERICA}"]
