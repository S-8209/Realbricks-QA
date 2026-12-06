"""Web sign-up cases from "Realbricks-Web-SignUp-Test-Cases.md". Test names carry the document's case id. Staging only.

Staging allows about 5 sign-up requests per IP before HTTP 429; tests that need a real request skip when it is active.
Set CLEAR_STAGING_CACHE=1 to lift the limit before each 'mutating' test. This is off by default because it clears the
whole shared backend cache, which also resets other people's lockouts.

Tests marked 'mutating' create real accounts on staging. Accounts must never be deleted by hand.
"""
import os
import random
import re
import string

import pytest
import requests
from playwright.sync_api import Page, expect

from realbricks.Configs.constants import API_BASE_URL, SIGN_UP_URL, SUCCESS_SIGN_UP_URL
from realbricks.Page.sign_up import SignUp
from realbricks.mobile.api import ENCRYPTED_TEST_PASSWORD, login_token
from realbricks.Utils.utils import _random_email

pytestmark = pytest.mark.regression

SIGNUP_PATH = "/api/v1/auth/signup"
RATE_LIMITED = "staging sign-up rate limit (HTTP 429) is active; rerun later"


@pytest.fixture(autouse=True)
def optional_cache_clear(request):
    if os.getenv("CLEAR_STAGING_CACHE") == "1" and request.node.get_closest_marker("mutating"):
        requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)


def _unique(length: int) -> str:
    return "".join(random.choice(string.ascii_lowercase) for _ in range(length))


def _body(**overrides) -> dict:
    body = {"firstName": "Signup", "lastName": "Check", "email": _random_email("sd"), "countryCode": "US",
            "countryPhoneCode": "+1", "phoneNumber": "1234567890", "subscribeForSMS": False,
            "password": ENCRYPTED_TEST_PASSWORD}
    body.update(overrides)
    return body


def _post_signup(body: dict) -> requests.Response:
    response = requests.post(f"{API_BASE_URL}{SIGNUP_PATH}?accountType=INDIVIDUAL", json=body, timeout=60)
    if response.status_code == 429:
        pytest.skip(RATE_LIMITED)
    return response


def _login_data(email: str) -> dict:
    response = requests.post(f"{API_BASE_URL}/api/v1/login", params={"loginType": "Web"},
                             json={"email": email, "password": ENCRYPTED_TEST_PASSWORD}, timeout=30)
    data = (response.json() or {}).get("data")
    assert data, f"login for {email} failed: {response.status_code} {response.text[:200]}"
    return data


def _verify(token: str) -> requests.Response:
    return requests.get(f"{API_BASE_URL}/api/v1/user/verify-email", params={"token": token},
                        allow_redirects=False, timeout=30)


def _new_account() -> str:
    body = _body()
    response = _post_signup(body)
    assert response.status_code == 201, f"{response.status_code} {response.text[:200]}"
    return body["email"]


def _filled_form(page: Page, user: dict) -> SignUp:
    sign = SignUp(page, user)
    sign.sign_up()
    return sign


def _stub_signup(page: Page, status: int, message: str) -> list:
    """Answer the sign-up request inside the browser, so nothing reaches staging. Returns the captured requests."""
    sent = []

    def handle(route):
        if route.request.method != "POST":
            return route.continue_()
        sent.append(route.request)
        route.fulfill(status=status, json={"message": message, "statusCode": status},
                      headers={"access-control-allow-origin": "*"})

    page.route(f"**{SIGNUP_PATH}*", handle)
    return sent


# ── Verification link ─────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def unverified_email():
    """One account shared by N-09 and E-13, to stay inside the sign-up rate limit."""
    return _new_account()


@pytest.mark.smoke
@pytest.mark.mutating
def test_n09_changed_verification_token_is_rejected(unverified_email):
    """N-09 - A verification link with a changed token is rejected and the account stays unverified."""
    header, payload, signature = login_token(unverified_email).split(".")
    changed = ("A" if signature[0] != "A" else "B") + signature[1:]
    response = _verify(f"{header}.{payload}.{changed}")
    assert response.status_code < 500, f"server error: {response.status_code} {response.text[:200]}"
    assert _login_data(unverified_email)["isEmailVerified"] is False, (
        f"account was verified by a changed token (verify-email gave {response.status_code})")


@pytest.mark.mutating
def test_e13_verification_link_used_twice(unverified_email):
    """E-13 - The first use verifies; the second gives no server error and the account stays verified."""
    token = login_token(unverified_email)
    first = _verify(token)
    assert first.status_code == 302, f"first use: {first.status_code} {first.text[:200]}"
    second = _verify(token)
    assert second.status_code < 500, f"second use: {second.status_code} {second.text[:200]}"
    assert second.headers.get("location", "").find("verify-email") == -1, "second use redirects back to itself"
    assert _login_data(unverified_email)["isEmailVerified"] is True


# ── Account-creating edge cases ───────────────────────────────────────────────

@pytest.mark.mutating
def test_e07_double_click_creates_one_account(sign_up_page: Page, default_user):
    """E-07 - Clicking Sign Up twice quickly creates one account."""
    sign = _filled_form(sign_up_page, default_user)
    statuses = []
    sign_up_page.on("response", lambda r: statuses.append(r.status)
                    if SIGNUP_PATH in r.url and r.request.method == "POST" else None)
    sign.loc_button_sign_up.dblclick()
    sign_up_page.wait_for_timeout(8000)
    if statuses and set(statuses) == {429}:
        pytest.skip(RATE_LIMITED)
    assert statuses.count(201) == 1, f"sign-up responses: {statuses}"
    assert len(statuses) == 1, f"second click sent another request: {statuses}"
    expect(sign_up_page).to_have_url(SUCCESS_SIGN_UP_URL)


@pytest.mark.mutating
def test_e01_real_15_letter_code_is_accepted():
    """E-01 - PREACHERSUPPORT, a real user's 15-letter code, is not treated as a bot code."""
    response = _post_signup(_body(referredBy="PREACHERSUPPORT"))
    assert response.status_code == 201, f"{response.status_code} {response.text[:200]}"


def _email_of_length(length: int) -> str:
    """Valid address on the reserved example.com domain: 64-character local part, labels of at most 63."""
    local = _unique(64)
    remaining = length - len(local) - len("@") - len(".example.com")
    labels = []
    while remaining > 63:
        labels.append(_unique(60))
        remaining -= 61
    labels.append(_unique(remaining))
    email = f"{local}@{'.'.join(labels)}.example.com"
    assert len(email) == length
    return email


@pytest.mark.mutating
def test_e08_254_character_email_is_accepted():
    """E-08 - The longest valid email (254 characters) is accepted."""
    response = _post_signup(_body(email=_email_of_length(254)))
    assert response.status_code == 201, f"{response.status_code} {response.text[:200]}"


@pytest.mark.mutating
def test_e08_longer_email_is_rejected():
    """E-08 - An email over 254 characters is rejected."""
    response = _post_signup(_body(email=_email_of_length(255)))
    assert 400 <= response.status_code < 500, f"255 characters: {response.status_code} {response.text[:200]}"


@pytest.mark.mutating
def test_e09_email_with_plus_and_dots_is_accepted():
    """E-09 - first.last+tag@ style addresses are accepted."""
    response = _post_signup(_body(email=f"first.last+{_unique(8)}@yopmail.com"))
    assert response.status_code == 201, f"{response.status_code} {response.text[:200]}"


@pytest.mark.mutating
def test_e11_accented_name_is_stored_correctly():
    """E-11 - Accents, apostrophes and hyphens are accepted and stored unchanged."""
    body = _body(firstName="José", lastName="O'Brien-Smith")
    response = _post_signup(body)
    assert response.status_code == 201, f"{response.status_code} {response.text[:200]}"
    data = _login_data(body["email"])
    assert "José" in str(data) and "O'Brien-Smith" in str(data), "name was not stored as entered"


@pytest.mark.mutating
def test_e12_emoji_in_name_is_rejected_or_stripped():
    """E-12 - An emoji in the name is rejected by the server, or removed before it is stored."""
    body = _body(firstName="Sagar 😀")
    response = _post_signup(body)
    assert response.status_code < 500, f"{response.status_code} {response.text[:200]}"
    if response.status_code == 201:
        assert "😀" not in str(_login_data(body["email"])), "emoji was accepted and stored"


@pytest.mark.mutating
def test_e15_retry_after_network_failure(sign_up_page: Page, default_user):
    """E-15 - A failed request shows an error; the retry creates the account."""
    sign = _filled_form(sign_up_page, default_user)
    pattern = f"**{SIGNUP_PATH}*"
    sign_up_page.route(pattern, lambda route: route.abort("internetdisconnected"))
    sign.loc_button_sign_up.click()
    expect(sign.loc_notification.first).to_be_visible(timeout=15000)
    expect(sign_up_page).to_have_url(re.compile(r"/sign-up/?$"))
    sign_up_page.unroute(pattern)
    with sign_up_page.expect_response(lambda r: SIGNUP_PATH in r.url and r.request.method == "POST") as info:
        sign.loc_button_sign_up.click()
    if info.value.status == 429:
        pytest.skip(RATE_LIMITED)
    assert info.value.status == 201, f"retry gave {info.value.status}"


def test_e20_pasted_code_with_extra_text_is_rejected():
    """E-20 - 'Code: REALBRICKS50' is not accepted as REALBRICKS50. Sends one rejected request."""
    response = _post_signup(_body(referredBy="CODE: REALBRICKS50"))
    assert response.status_code == 400, f"{response.status_code} {response.text[:200]}"


# ── Browser-only checks: nothing is created ───────────────────────────────────

@pytest.mark.smoke
@pytest.mark.parametrize("password, valid", [
    pytest.param("Aa1!aaa", False, id="7-chars"),
    pytest.param("Aa1!aaaa", True, id="8-chars"),
    pytest.param("Aa1!" + "a" * 16, True, id="20-chars"),
    pytest.param("Aa1!" + "a" * 17, False, id="21-chars"),
])
def test_e10_password_length_boundaries(sign_up_page: Page, password, valid):
    """E-10 - 8 and 20 characters are accepted; 7 and 21 are rejected."""
    sign = SignUp(sign_up_page)
    sign.loc_password.fill(password)
    sign.loc_email.click()
    sign_up_page.wait_for_timeout(1000)
    if valid:
        expect(sign.loc_invalid_password_message).to_be_hidden()
        expect(sign.loc_password).to_have_value(password)
    else:
        truncated = len(sign.loc_password.input_value()) < len(password)
        assert truncated or sign.loc_invalid_password_message.is_visible(), f"{len(password)} characters not blocked"


def test_e06_back_and_forward_after_referral_error(page: Page, default_user):
    """E-06 - After a referral error, Back then Forward leaves a form that can be submitted again."""
    page.goto(f"{SIGN_UP_URL.rsplit('/', 1)[0]}/login", wait_until="domcontentloaded")
    page.goto(SIGN_UP_URL)
    sent = _stub_signup(page, 400, "The referral code you entered is not valid.")
    sign = _filled_form(page, default_user)
    sign.enter_referral_code("NOTAREALCODE")
    sign.loc_button_sign_up.click()
    expect(sign.loc_notification.first).to_be_visible(timeout=15000)
    page.go_back()
    page.go_forward()
    expect(sign.loc_button_sign_up).to_be_visible(timeout=15000)
    sign = _filled_form(page, default_user)
    sign.loc_referral.fill("")
    sign.loc_button_sign_up.click()
    page.wait_for_timeout(3000)
    assert len(sent) == 2, f"expected a second submit, saw {len(sent)} request(s)"


def test_e16_sign_up_is_not_usable_before_scripts_load(page: Page):
    """E-16 - While the app's scripts are still loading there is no working Sign Up button."""
    held = []
    page.route(re.compile(r".*staging-fe\.realbricks\.com/.*\.js(\?.*)?$"), lambda route: held.append(route))
    page.goto(SIGN_UP_URL, wait_until="commit")
    page.wait_for_timeout(5000)
    assert held, "no script request was held, so the check proves nothing"
    button = SignUp(page).loc_button_sign_up
    assert button.count() == 0 or not button.is_enabled(), "Sign Up is usable before the app has loaded"
    page.unroute_all(behavior="ignoreErrors")
    for route in held:
        route.continue_()


def test_e17_logged_in_user_cannot_use_sign_up(logged_in_page: Page):
    """E-17 - A logged-in user who opens /sign-up is redirected or told they are already logged in."""
    logged_in_page.wait_for_timeout(3000)
    logged_in_page.goto(SIGN_UP_URL, wait_until="domcontentloaded")
    logged_in_page.wait_for_timeout(5000)
    form_open = SignUp(logged_in_page).loc_button_sign_up.is_visible()
    told = logged_in_page.get_by_text(re.compile("already (logged|signed) in", re.I)).count()
    assert not form_open or told, f"sign-up form is open to a logged-in user at {logged_in_page.url}"


@pytest.mark.parametrize("width", [1440, 1024, 768, 375])
def test_e18_layout_at_common_widths(sign_up_page: Page, width):
    """E-18 - No horizontal overflow and every field is on screen. Overlap between elements is not checked."""
    sign_up_page.set_viewport_size({"width": width, "height": 900})
    sign = SignUp(sign_up_page)
    expect(sign.loc_button_sign_up).to_be_visible(timeout=15000)
    sign_up_page.wait_for_timeout(1000)
    overflow = sign_up_page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 0, f"page scrolls sideways by {overflow}px at {width}px"
    for field in (sign.loc_first_name, sign.loc_last_name, sign.loc_email, sign.loc_phone, sign.loc_password,
                  sign.loc_referral, sign.loc_button_sign_up):
        box = field.bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= width, f"off screen at {width}px: {box}"


def test_e19_keyboard_only_sign_up(sign_up_page: Page, default_user):
    """E-19 - Every field can be reached with Tab and the form submitted with Enter. Focus styling is not checked."""
    sent = _stub_signup(sign_up_page, 400, "stubbed by test")
    sign = SignUp(sign_up_page, default_user)
    expect(sign.loc_button_sign_up).to_be_visible(timeout=15000)
    values = {"firstName": default_user["first_name"], "lastName": default_user["last_name"],
              "email": default_user["email"], "phoneNumber": default_user["number"],
              "password": default_user["password"]}
    sign.loc_first_name.focus()
    filled, checked, submitted = set(), 0, False
    for _ in range(40):
        info = sign_up_page.evaluate("() => { const e = document.activeElement; return {id: e.id, type: e.type, "
                                     "tag: e.tagName, text: (e.innerText || '').trim()}; }")
        if info["id"] in values and info["id"] not in filled:
            sign_up_page.keyboard.type(values[info["id"]])
            filled.add(info["id"])
        elif info["type"] == "checkbox":
            sign_up_page.keyboard.press("Space")
            checked += 1
        elif info["tag"] == "BUTTON" and info["text"] == "Sign Up":
            sign_up_page.keyboard.press("Enter")
            submitted = True
            break
        sign_up_page.keyboard.press("Tab")
    assert filled == set(values), f"not reached by Tab: {set(values) - filled}"
    assert checked >= 1, "terms checkbox not reached by Tab"
    assert submitted, "Sign Up button not reached by Tab"
    sign_up_page.wait_for_timeout(3000)
    assert len(sent) == 1, "Enter on Sign Up did not submit the form"
