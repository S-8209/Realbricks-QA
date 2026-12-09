"""End to end: a new investor signs up, completes onboarding, links a bank and makes a first primary purchase.

One test, one fresh account per run (counts against the staging sign-up limit of about 5 per IP; the test skips on
HTTP 429. CLEAR_STAGING_CACHE=1, or running with -m smoke, clears the limit first). Part of the release smoke set. It leaves one pending primary order of
E2E_SHARES shares on PRIMARY_SMOKE_PROPERTY_ID (default 302) for a person to settle in the Dwolla sandbox.

Steps and checks
 1. Sign up (individual)                     -> POST /auth/signup is 201
 2. Verify email, set PIN, onboarding, terms -> the link-bank page opens by itself (KYC verified automatically)
 3. Connect bank through Plaid (Chase)       -> "Bank added successfully."; one bank, Primary, ***0000, Verified
 4. Property page > Buy > PIN                -> Create buy order shows the property and its share price
 5. Enter E2E_SHARES shares                  -> investment = shares x price, fee $2.50, total = investment + fee
 6. Preview                                  -> same values; payment is the linked bank ***0000
 7. Place order > Subscription Agreement     -> purchaser, shares, amount (investment, no fee), North Capital,
                                                no Dalmore; Agree to terms
 8. Success screen                           -> "You're an investor!" with shares, price and property
 9. Portfolio                                -> Open Orders: one IPO row, quantity, total; wallet still $0.00;
                                                property not yet in My Assets
10. Balances & Transactions                  -> Buy (Primary) under Pending; popup values add up
"""
import re
from decimal import Decimal

import pytest
import requests
from playwright.sync_api import expect

from realbricks.Configs.constants import API_BASE_URL, BASE_URL, SIGN_UP_URL
from realbricks.Page.bank_page import PaymentMethodsPage
from realbricks.Page.sign_up import SignUp
from realbricks.test.test_onboarding_bank import (_add_bank_from_link_bank_page, _on_link_bank_page,
                                                  _submit_sign_up, fresh_context)  # noqa: F401 (fixture)
from realbricks.test.test_primary_new_user import (FEE, SMOKE_PROPERTY_ID, balances_page, expected, modal, money,
                                                   my_assets_rows, open_buy, order_form, portfolio_card,
                                                   portfolio_open_orders, prop, set_shares, transaction_rows)
from realbricks.test_data.sign_up_data import valid_sign_Up_details
from realbricks.Utils.utils import _random_email

E2E_SHARES = 5

pytestmark = [pytest.mark.regression, pytest.mark.mutating, pytest.mark.e2e, pytest.mark.smoke]


@pytest.fixture(autouse=True)
def lift_signup_limit_for_smoke(request):
    """A smoke run sends several sign-ups in a row; clear the staging cache (which holds the limit) first, as the
    sign-up and bank smoke tests do."""
    if "smoke" in (request.config.getoption("-m") or ""):
        try:
            requests.get(f"{API_BASE_URL}/api/clear-cache", params={"cacheType": "all"}, timeout=30)
        except requests.RequestException:
            pass


def test_e2e_new_investor_onboarding_bank_and_first_primary_purchase(fresh_context):
    page = fresh_context
    user = {**valid_sign_Up_details, "email": _random_email("e2e")}
    p = prop(SMOKE_PROPERTY_ID)
    want = expected(E2E_SHARES, p["price"])

    # 1-2. Sign up and onboard
    page.goto(SIGN_UP_URL, wait_until="domcontentloaded", timeout=120_000)
    sign = SignUp(page, user)
    sign.sign_up()
    _submit_sign_up(page, sign)
    sign.email_verification()
    sign.pin_setup()
    sign.user_onboarding()
    sign.Investment_range()
    page = sign.np
    _on_link_bank_page(page)

    # 3. Link a bank on the page onboarding ends on
    _add_bank_from_link_bank_page(page)
    payments = PaymentMethodsPage(page).open().wait_for_banks(1)
    assert payments.numbers() == ["***0000"] and payments.primary_numbers() == ["***0000"]
    token = page.evaluate("localStorage.getItem('access_token')")
    banks = requests.get(f"{API_BASE_URL}/api/v1/payment/funding-sources",
                         headers={"Authorization": f"Bearer {token}"}, timeout=60).json()["data"]["banks"]
    assert [b["bankVerificationStatus"] for b in banks] == ["Verified"], banks

    # 4. Open the order form
    buy = open_buy(page, user, SMOKE_PROPERTY_ID)
    text = modal(page).inner_text()
    assert "Create buy order" in text and p["name"] in text
    assert money(text.split("Share Price", 1)[1]) == p["price"]

    # 5. Order form totals
    form = set_shares(page, E2E_SHARES)
    assert money(form["investment"]) == want["investment"], form
    assert money(form["fee"]) == FEE, form
    assert money(form["total"]) == want["total"], form
    assert form["preview_enabled"]

    # 6. Preview: same values, paid from the linked bank
    buy.click_preview_order()
    review = modal(page)
    expect(review).to_contain_text("Review buy order")
    review_text = review.inner_text()
    after = lambda label: re.search(re.escape(label) + r"\s*\n\s*([^\n]+)", review_text).group(1)
    assert int(after("Shares")) == E2E_SHARES
    assert money(after("Price per Share")) == p["price"]
    assert money(after("Total Investment (USD)")) == want["investment"]
    assert money(after("Platform Fee")) == FEE
    assert money(after("Total Purchase (USD)")) == want["total"]
    assert re.search(r"Chase\s*\n?\s*\*\*\*\s?0000", review_text), "the linked bank is not the payment method"

    # 7. Subscription agreement
    buy.loc_checkbox_legal.check()
    buy.loc_place_order.click()
    expect(modal(page)).to_contain_text("Subscription Agreement", timeout=90_000)
    agreement = modal(page).inner_text()
    assert re.search(r"Legal name of Purchaser:\s*\n+\s*" + f"{user['first_name']} {user['last_name']}", agreement)
    assert re.search(r"Interests subscribed for:\s*\n+\s*" + str(E2E_SHARES) + r"\b", agreement)
    aggregate = re.search(r"Aggregate Price[^:]*:\s*\n+\s*(\$[\d,.]+)", agreement).group(1)
    assert money(aggregate) == want["investment"], aggregate
    assert "North Capital Private Securities Corporation" in agreement and "Dalmore" not in agreement
    buy.loc_checkbox_attest.check()
    buy.loc_checkbox_subscription.check()
    buy.loc_agree_terms.click()

    # 8. Success screen
    buy.verify_purchase_success()
    expect(modal(page)).to_contain_text(f"{E2E_SHARES} share(s) (${p['price']} each) of {p['name']}")

    # 9. Portfolio: pending order, wallet untouched, not yet an asset
    rows = [r for r in portfolio_open_orders(page) if r["Property"] == p["name"]]
    assert len(rows) == 1, [{k: v for k, v in r.items() if k != "_row"} for r in rows]
    row = rows[0]
    assert row["Type"] == "IPO" and row["Category"] == "Purchased"
    assert int(row["Quantity"]) == E2E_SHARES
    assert money(row["Order price"]) == p["price"]
    assert money(row["Total purchase"]) == want["total"]
    assert portfolio_card(page, "Available Wallet Balance") == Decimal("0.00")
    assert not [a for a in my_assets_rows(page) if p["name"] in a.get("Property", "")]

    # 10. Balances & Transactions: pending buy and its popup
    balances_page(page)
    tx = [t for t in transaction_rows(page) if p["name"] in t["text"] and "Primary" in t["text"]]
    assert len(tx) == 1 and tx[0]["group"].startswith("Pending"), tx
    page.locator(".trans-item").filter(has_text=p["name"]).first.locator(".trans-item__details").click()
    popup = page.locator(".ant-modal-content:visible").last
    expect(popup).to_contain_text("Total Cost")
    popup_text = popup.inner_text()
    value = lambda label: money(re.search(re.escape(label) + r":?\s*(\$[\d,.]+)", popup_text).group(1))
    assert "Buy - Primary Market" in popup_text and "Pending" in popup_text
    assert value("Price per share") == p["price"]
    assert value("Share(s) Price") == want["investment"]
    assert value("Platform Fee") == FEE
    assert value("Total Cost") == want["total"]
