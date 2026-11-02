from realbricks.Page.sign_up import SignUp
import time
from playwright.sync_api import Playwright , sync_playwright,Page
from realbricks.Page.base_page import BasePage
from realbricks.Page.add_bank_flow import Add_Bank_flow
from realbricks.Page.initial_buy_flow import BuyFlow
from realbricks.Configs.constants import SHARE_TYPE_CUSTOM, BASE_URL
from realbricks.conftest import default_user

def create_ready_user(sign_up_page:Page,default_user):
    sign = SignUp(sign_up_page,default_user)
    sign.sign_up()
    sign.submit_sign_up()
    sign.email_verification()
    sign.pin_setup()
    sign.user_onboarding()
    sign.Investment_range()
    sign.skip_add_bank()

    
    add_bank = Add_Bank_flow(sign.np)
    add_bank.add_bank_navigation()
    add_bank.add_bank_flow()
    time.sleep(5)
    buy = BuyFlow(sign.np)
    buy.initial_offering_navigation()
    buy.click_buy_now()
    buy.buy_share()
    buy.share_selection(share_type=SHARE_TYPE_CUSTOM,amount='1')
    buy.click_preview_order()
    buy.accept_legal_terms()

    # buy primary shares next, once we see that page object

    return sign.u

# with sync_playwright() as p:
#         browser = p.chromium.launch(headless=False)
#         page = browser.new_page()
#         page.goto("https://www.staging-fe.realbricks.com/sign-up")

#         user = create_ready_user(page, test_user)
#         print(user)

#         browser.close()

def test_create_ready_user(sign_up_page: Page, default_user):
    user = create_ready_user(sign_up_page, default_user)
    print(user)