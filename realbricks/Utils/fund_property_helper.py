import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../../')
import logging
from playwright.sync_api import Page
from realbricks.Page.initial_buy_flow import BuyFlow
from realbricks.Configs.constants import SHARE_TYPE_CUSTOM, LOGIN_URL

logger = logging.getLogger(__name__)

SHARES_PER_USER = 140
PROPERTY_URL = "..."  # TODO: real property page URL


def login_as(page: Page, email: str, password: str, pin: str = "0000") -> None:
    """Log in as an already-registered user."""
    page.goto("https://www.staging-fe.realbricks.com/")
    page.get_by_role("link", name="Log in").click()
    page.locator("#email").fill(email)
    page.locator("#password").fill(password)
    page.get_by_role("button", name="Log in").click()
    for i, ch in enumerate(pin):
        page.get_by_role("textbox", name=f"SingleInput-{i}").fill(ch)
    logger.info(f"Logged in as: {email}")

def fund_property_with_existing_users(playwright, users: list):
    """Each user gets their own isolated browser context — no shared session, no logout needed."""
    browser = playwright.chromium.launch(headless=False)

    for i, user in enumerate(users, start=1):
        logger.info(f"User {i}/{len(users)}: {user['email']} ({user['account_type']})")

        context = browser.new_context()   # ← fresh, isolated session every time
        user_page = context.new_page()

        login_as(user_page, user["email"], user["password"], user["pin"])

        # user_page.goto(PROPERTY_URL)
        buy = BuyFlow(user_page)
        # buy.click_buy_now()
        buy.buy_share()
        buy.share_selection(share_type=SHARE_TYPE_CUSTOM, amount=str(SHARES_PER_USER))
        buy.click_preview_order()
        buy.accept_legal_terms()
        buy.verify_purchase_success()

        logger.info(f"{user['email']} completed purchase of {SHARES_PER_USER} shares")
        context.close()   # closes this user's entire session cleanly

    logger.info(f"Funding complete: {SHARES_PER_USER * len(users)} shares purchased across {len(users)} users")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    from realbricks.test_data.property_funding_data import FUNDING_TEST_USERS

    with sync_playwright() as playwright:
        fund_property_with_existing_users(playwright, FUNDING_TEST_USERS)