"""RDS-1056 Part 1: referral-code validation on web sign-up. Test names carry the TC id from the ticket's test cases.

Part 2 (one-time bot-account clean-up) is not automated here: it changes real accounts and must wait for the approved
candidate list and count from Mike J.

Account-creating tests are marked 'mutating' (they add real users on staging) and skip, rather than fail, when staging's
sign-up rate limit (HTTP 429) is active.
"""
import json
import os
import random
import re
import string

import pytest
import requests
from playwright.sync_api import Page, expect

from realbricks.Configs.constants import API_BASE_URL, SIGN_UP_URL, SUCCESS_SIGN_UP_URL
from realbricks.Page.sign_up import SignUp
from realbricks.Utils.utils import _random_email

pytestmark = [pytest.mark.regression, pytest.mark.ticket("RDS-1056")]

USER_CODE = "JS27F6"
INTERNAL_CODES = ["REALBRICKS50", "BP50", "ORAAT50", "RBTV", "REDFIN50", "EPIC50", "JIM50", "BRICK", "JORDAN50",
                  "EVERNEST50", "NASHVILLE50", "DALLAS50", "RALEIGH50"]
NOT_FOUND = "Code not found"
SERVER_REJECTION = "The referral code you entered is not valid"
# CryptoJS ciphertext of the standard test password; the sign-up form sends the password in this encrypted form
ENCRYPTED_TEST_PASSWORD = "U2FsdGVkX1/0MFTNEHA8RfsGphmQcDeOmD+yljx6Ufg="


@pytest.fixture(autouse=True)
def clear_staging_cache():
    """Staging's sign-up rate limit lives in the backend cache and trips after a few sign-ups. With
    CLEAR_STAGING_CACHE=1, clear it before each test so the account-creating tests don't skip with HTTP 429. Off by
    default: the cache is shared, so clearing it also resets other people's lockouts. Best effort: a failed clear is
    not a test failure."""
    if os.getenv("CLEAR_STAGING_CACHE") != "1":
        return
    try:
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
    except requests.RequestException:
        pass


def _unknown_code() -> str:
    return "".join(random.choice(string.ascii_uppercase) for _ in range(15))


def _signup_request(code=None, email=None) -> dict:
    body = {"firstName": "Referral", "lastName": "Check", "email": email or _random_email("rf"), "countryCode": "US",
            "countryPhoneCode": "+1", "phoneNumber": "1234567890", "subscribeForSMS": False,
            "password": ENCRYPTED_TEST_PASSWORD}
    if code is not None:
        body["referredBy"] = code
    return body


def _post_signup(body: dict) -> requests.Response:
    response = requests.post(f"{API_BASE_URL}/api/v1/auth/signup?accountType=INDIVIDUAL", json=body, timeout=60)
    if response.status_code == 429:
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    return response


def _skip_if_rate_limited(page: Page, sign: SignUp) -> None:
    if sign.loc_notification.filter(has_text="Too many requests").count():
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")


def _filled_form(page: Page, user: dict, code: str = None) -> SignUp:
    sign = SignUp(page, user)
    sign.sign_up()
    if code is not None:
        sign.enter_referral_code(code)
    return sign


# ── Valid codes ───────────────────────────────────────────────────────────────

@pytest.mark.mutating
def test_tc01_valid_user_code_signs_up(sign_up_page: Page, default_user):
    """TC-01 - A valid user-generated code shows no message and signup succeeds."""
    sign = _filled_form(sign_up_page, default_user, USER_CODE)
    assert sign.referral_messages() == [], f"unexpected message on a valid code: {sign.referral_messages()}"
    sign.submit_sign_up(wait_for_confirmation=False)
    sign_up_page.wait_for_timeout(3000)
    _skip_if_rate_limited(sign_up_page, sign)
    expect(sign_up_page).to_have_url(SUCCESS_SIGN_UP_URL)


@pytest.mark.mutating
@pytest.mark.parametrize("code", [pytest.param(c, marks=pytest.mark.smoke) if c == "REALBRICKS50" else c
                                  for c in INTERNAL_CODES])
def test_tc02_each_internal_code_is_accepted(code):
    """TC-02 - Every confirmed internal code is accepted by sign-up."""
    response = _post_signup(_signup_request(code))
    assert response.status_code == 201, f"{code} rejected: {response.status_code} {response.text[:150]}"


# ── Unknown codes: no live check; the API rejects them when Sign Up is pressed ──

def _submit_and_expect_rejection(page: Page, sign: SignUp) -> None:
    sign.submit_sign_up(wait_for_confirmation=False)
    expect(sign.loc_notification.filter(has_text=SERVER_REJECTION).first).to_be_visible(timeout=15000)
    expect(page).to_have_url(re.compile(r"/sign-up/?$"))


@pytest.mark.smoke
def test_tc03_random_15_letter_code_is_rejected_on_submit(sign_up_page: Page, default_user):
    """TC-03 - A random 15-letter uppercase code gives "The referral code you entered is not valid..." on Sign Up."""
    sign = _filled_form(sign_up_page, default_user, _unknown_code())
    _submit_and_expect_rejection(sign_up_page, sign)


def test_tc04_zip_code_is_rejected_on_submit(sign_up_page: Page, default_user):
    """TC-04 - A zip code (33770) gives the same message on Sign Up."""
    sign = _filled_form(sign_up_page, default_user, "33770")
    _submit_and_expect_rejection(sign_up_page, sign)


def test_tc04_zip_code_is_rejected_by_the_server():
    """TC-04 - The server rejects 33770 as a referral code."""
    response = _post_signup(_signup_request("33770"))
    assert response.status_code == 400 and SERVER_REJECTION in response.text, response.text[:200]


def test_tc05_error_comes_from_the_signup_api_when_the_button_is_pressed(sign_up_page: Page, default_user):
    """TC-05 - Leaving the field sends no request; with all fields filled, pressing Sign Up calls the sign-up API and
    its 400 response is what shows the error."""
    sign = SignUp(sign_up_page, default_user)
    sign.sign_up()
    seen = []
    sign_up_page.on("request", lambda r: seen.append(r.url) if "/api/" in r.url else None)
    sign.enter_referral_code(_unknown_code())
    sign_up_page.wait_for_timeout(1500)
    assert not seen, f"a request was sent just by leaving the field: {seen}"
    with sign_up_page.expect_response(lambda r: "/auth/signup" in r.url) as resp:
        sign.submit_sign_up(wait_for_confirmation=False)
    assert resp.value.status in (400, 429), resp.value.status
    if resp.value.status == 429:
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    expect(sign.loc_notification.filter(has_text=SERVER_REJECTION).first).to_be_visible(timeout=15000)


@pytest.mark.smoke
@pytest.mark.mutating
def test_tc06_empty_referral_signs_up(sign_up_page: Page, default_user):
    """TC-06 - A blank referral field is valid and signup succeeds."""
    sign = _filled_form(sign_up_page, default_user)
    sign.submit_sign_up(wait_for_confirmation=False)
    sign_up_page.wait_for_timeout(3000)
    _skip_if_rate_limited(sign_up_page, sign)
    expect(sign_up_page).to_have_url(SUCCESS_SIGN_UP_URL)


@pytest.mark.mutating
def test_tc07_error_clears_after_correction(sign_up_page: Page, default_user):
    """TC-07 - After the unknown-code error, clearing the referral field and pressing Sign Up succeeds."""
    sign = _filled_form(sign_up_page, default_user, _unknown_code())
    _submit_and_expect_rejection(sign_up_page, sign)
    sign.enter_referral_code("")
    sign.submit_sign_up(wait_for_confirmation=False)
    sign_up_page.wait_for_timeout(3000)
    _skip_if_rate_limited(sign_up_page, sign)
    expect(sign_up_page).to_have_url(SUCCESS_SIGN_UP_URL)


# ── Server-side rejection ────────────────────────────────────────────────────

def test_tc08_server_rejects_unknown_code_at_submit(sign_up_page: Page, default_user):
    """TC-08 - Submitting an unknown code (no live check in the way) is rejected: no account, the form stays, and the
    server's message is shown."""
    sign = _filled_form(sign_up_page, default_user, _unknown_code())
    sign.submit_sign_up(wait_for_confirmation=False)
    expect(sign.loc_notification.filter(has_text=SERVER_REJECTION).first).to_be_visible(timeout=15000)
    expect(sign_up_page).to_have_url(re.compile(r"/sign-up/?$"))


@pytest.mark.smoke
def test_tc09_direct_request_with_unknown_code_is_not_accepted():
    """TC-09 - A request sent straight to the sign-up endpoint with an unknown code is refused and gives no token."""
    response = _post_signup(_signup_request(_unknown_code()))
    assert response.status_code == 400, f"expected 400, got {response.status_code}: {response.text[:150]}"
    body = response.json()
    assert body.get("isError") is True and SERVER_REJECTION in body.get("message", ""), body
    assert "accessToken" not in response.text


@pytest.mark.mutating
def test_tc10_other_entries_are_kept_after_rejection(sign_up_page: Page, default_user):
    """TC-10 - After a rejection the other fields keep their values; fixing only the referral field signs up."""
    sign = _filled_form(sign_up_page, default_user, _unknown_code())
    sign.submit_sign_up(wait_for_confirmation=False)
    expect(sign.loc_notification.filter(has_text=SERVER_REJECTION).first).to_be_visible(timeout=15000)
    assert sign.loc_first_name.input_value() == default_user["first_name"]
    assert sign.loc_last_name.input_value() == default_user["last_name"]
    assert sign.loc_email.input_value() == default_user["email"]
    assert sign.loc_phone.input_value().replace(" ", "") != "", "phone number was cleared"
    sign.enter_referral_code(USER_CODE)
    sign.submit_sign_up(wait_for_confirmation=False)
    sign_up_page.wait_for_timeout(3000)
    _skip_if_rate_limited(sign_up_page, sign)
    expect(sign_up_page).to_have_url(SUCCESS_SIGN_UP_URL)


# ── Exposure of the code list ────────────────────────────────────────────────

@pytest.mark.smoke
def test_tc11_internal_code_list_is_not_sent_to_the_browser(page: Page):
    """TC-11 - The valid internal codes are not in the page source, the JavaScript bundles or the responses."""
    texts = []
    page.on("response", lambda r: texts.append((r.url, r.text())) if r.request.resource_type in ("script", "xhr", "fetch", "document") and r.ok else None)
    page.goto(SIGN_UP_URL, wait_until="networkidle")
    texts.append(("page source", page.content()))
    assert len(texts) > 2, "nothing was captured to scan"
    found = {}
    for code in INTERNAL_CODES:
        pattern = re.compile(rf"""["'`>\s]{re.escape(code)}["'`<\s]""")
        hits = [url[-45:] for url, body in texts if pattern.search(body)]
        if hits:
            found[code] = hits
    assert not found, f"internal codes are visible to the browser: {found}"


# ── Open questions, answered by the product owner ────────────────────────────

@pytest.mark.mutating
def test_oq2_leading_and_trailing_spaces_are_trimmed():
    """Open question 2 (answered: yes, trim) - ' BRICK ' is accepted like 'BRICK'."""
    response = _post_signup(_signup_request(" BRICK "))
    assert response.status_code == 201, f"{response.status_code}: {response.text[:150]}"


def test_oq1_codes_are_uppercase_only():
    """Open question 1 (answered: always capital) - a lower-case version of a valid code is not accepted."""
    response = _post_signup(_signup_request("realbricks50"))
    assert response.status_code == 400 and SERVER_REJECTION in response.text, response.text[:200]


# ── Additional cases: how the field handles typed input (TC-14 to TC-19) ─────
# Product decisions: the field shows what is typed or pasted in capitals (CSS only: the form turns it to capitals when
# it submits) and trims spaces as they are entered.

def _sent_code(response) -> str:
    """The referral code the form actually sent to the sign-up API."""
    return json.loads(response.request.post_data).get("referredBy")


def _submit_capture(page: Page, sign: SignUp):
    """Press Sign Up and return the sign-up API response, skipping while staging's rate limit is active."""
    with page.expect_response(lambda r: "/auth/signup" in r.url, timeout=20000) as resp:
        sign.submit_sign_up(wait_for_confirmation=False)
    if resp.value.status == 429:
        pytest.skip("staging sign-up rate limit (HTTP 429) is active; rerun later")
    return resp.value


@pytest.mark.mutating
def test_tc14_lowercase_valid_code_is_shown_in_capitals_and_accepted(sign_up_page: Page, default_user):
    """TC-14 - 'jS27F6' is shown in capitals, sent as 'JS27F6', and signup succeeds (case decision: always capitals)."""
    sign = _filled_form(sign_up_page, default_user, "jS27F6")
    assert sign.loc_referral.evaluate("e => getComputedStyle(e).textTransform") == "uppercase"
    response = _submit_capture(sign_up_page, sign)
    assert _sent_code(response) == USER_CODE
    assert response.status == 201


@pytest.mark.mutating
def test_tc15_surrounding_spaces_are_trimmed(sign_up_page: Page, default_user):
    """TC-15 - ' JS27F6 ' is trimmed in the field to 'JS27F6' and signup succeeds (trim decision: trimmed on entry)."""
    sign = _filled_form(sign_up_page, default_user, " JS27F6 ")
    assert sign.loc_referral.input_value() == USER_CODE
    response = _submit_capture(sign_up_page, sign)
    assert _sent_code(response) == USER_CODE
    assert response.status == 201


@pytest.mark.parametrize("length", [14, 16])
def test_tc16_length_boundaries_are_rejected(sign_up_page: Page, default_user, length):
    """TC-16 - Uppercase strings of 14 and 16 letters are rejected with the not-valid message."""
    code = "".join(random.choice(string.ascii_uppercase) for _ in range(length))
    sign = _filled_form(sign_up_page, default_user, code)
    _submit_and_expect_rejection(sign_up_page, sign)


def test_tc17_lowercase_15_letter_code_is_shown_in_capitals_and_rejected(sign_up_page: Page, default_user):
    """TC-17 - A random lowercase 15-letter string is shown in capitals, sent in capitals and rejected as unknown."""
    code = "".join(random.choice(string.ascii_lowercase) for _ in range(15))
    sign = _filled_form(sign_up_page, default_user, code)
    response = _submit_capture(sign_up_page, sign)
    assert _sent_code(response) == code.upper()
    assert response.status == 400 and SERVER_REJECTION in response.text(), response.text()[:150]
    expect(sign.loc_notification.filter(has_text=SERVER_REJECTION).first).to_be_visible(timeout=15000)


@pytest.mark.parametrize("payload", ["' OR 1=1 --", "<script>alert(1)</script>"], ids=["sql", "script"])
def test_tc18_special_characters_are_rejected_safely(sign_up_page: Page, default_user, payload):
    """TC-18 - Injection strings and emoji are rejected as unknown: no script runs and the server does not error."""
    dialogs = []
    sign_up_page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    sign = _filled_form(sign_up_page, default_user, payload)
    response = _submit_capture(sign_up_page, sign)
    assert response.status == 400, f"expected 400, got {response.status}: {response.text()[:150]}"
    assert SERVER_REJECTION in response.text()
    assert not dialogs, f"a script ran: {dialogs}"
    expect(sign.loc_notification.filter(has_text=SERVER_REJECTION).first).to_be_visible(timeout=15000)


def test_tc18_emoji_cannot_be_entered(sign_up_page: Page, default_user):
    """TC-18 - Emoji typed into the field are dropped, so the field stays empty (they never reach the server)."""
    sign = _filled_form(sign_up_page, default_user, "\U0001F600\U0001F680")
    assert sign.loc_referral.input_value() == ""
    assert sign.referral_messages() == []


@pytest.mark.mutating
def test_tc19_whitespace_only_field(sign_up_page: Page, default_user, record_property):
    """TC-19 - Spaces only: treated as empty (signup succeeds) or rejected as unknown; never a server error. The
    outcome is recorded in the report as 'tc19_outcome'."""
    sign = _filled_form(sign_up_page, default_user, "     ")
    response = _submit_capture(sign_up_page, sign)
    assert response.status < 500, f"server error {response.status}: {response.text()[:150]}"
    outcome = "treated as empty, signup succeeded" if response.status == 201 else f"rejected ({response.status})"
    record_property("tc19_outcome", outcome)
    print(f"TC-19 outcome: {outcome}")


# ── Not automated here ───────────────────────────────────────────────────────

@pytest.mark.skip(reason="TC-12 needs a new active internal code added and another removed in the staging backend, "
                         "which means writing to the code table on a shared database. Do by hand or with Mike J's seeded codes.")
def test_tc12_internal_list_changes_without_a_deploy():
    """TC-12 - A newly added internal code is accepted and a removed one is rejected, with no deploy."""


@pytest.mark.skip(reason="TC-13 is the mobile app, which is outside this web suite; covered by the mobile project.")
def test_tc13_mobile_signup_is_unchanged():
    """TC-13 - Mobile signup with an unknown code behaves as before this change."""
