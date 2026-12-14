import os

import pytest
from playwright.sync_api import Page

from realbricks.Configs.constants import LOGIN_URL, UPLOAD_ID
from realbricks.Page.base_page import BasePage

# Throwaway check: an account stuck at "Complete Account Setup". Set these in .env; the test skips without them.
SCRATCH_EMAIL = os.getenv("SCRATCH_USER_EMAIL")
SCRATCH_PASSWORD = os.getenv("SCRATCH_USER_PASSWORD")

class login_User(BasePage):
    def __init__(self,page:Page)->None:
        self.page = page

        self.fill_email=self.page.locator("#email")
        self.fill_password=self.page.locator("#password")
        self.submit_button=self.page.get_by_role("button", name="Log in")
        self.back_to_signup=self.page.get_by_role("button",name="Complete Account Setup")
        self.home_page=page.locator("//h2[normalize-space()='The Realbricks Marketplace']", has_text="The Realbricks Marketplace")
        # self.email_input=page.locator("#email").fill(self.user["email"])
        # ERROR MESSAGES
        self.creds=page.get_by_text("Please enter a valid email and password.")
        
        # self.user = user
    def Open(self):
        self.page.goto(LOGIN_URL)
    def Login(self):
        self.safe_fill(self.fill_email,SCRATCH_EMAIL,"fill email")
        self.safe_fill(self.fill_password,SCRATCH_PASSWORD,"Fill password")
    def login_button(self):
        self.safe_click(self.submit_button,"submit button")
    def OTP(self):
        self.fill_pin(self.page)
        self.safe_click(self.back_to_signup,"test")
    def select_drop_down(self):
        self.page.locator("div.ant-select-in-form-item").click()
        self.page.locator("#identification-anchor").get_by_text("Passport", exact=True).click()
        # with self.page.expect_file_chooser() as fc_info:  
        #     self.page.get_by_role("button",name="Upload ID").click()
        # file=fc_info.value
        self.page.locator('input[type="file"]').set_input_files(UPLOAD_ID)


            
def test_d(page: Page):
    if not (SCRATCH_EMAIL and SCRATCH_PASSWORD and UPLOAD_ID):
        pytest.skip("set SCRATCH_USER_EMAIL, SCRATCH_USER_PASSWORD and UPLOAD_ID_PATH in .env")
    sign=login_User(page)
    sign.Open()
    sign.Login()
    sign.login_button()
    sign.OTP()
    sign.select_drop_down()
            