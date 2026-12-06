"""Dev runner: execute the entity sign-up steps one by one; on a failure dump the screen (xml+png) and stop."""
import sys, time, traceback
from pathlib import Path
from appium import webdriver
from appium.options.common import AppiumOptions
from realbricks.mobile import config, api
from realbricks.mobile.screens.sign_up_screen import SignUpScreen, random_email
from realbricks.mobile.screens.login_screen import LoginScreen

out = Path(__file__).resolve().parents[1] / "page_sources" / "entity_run"; out.mkdir(parents=True, exist_ok=True)
caps = dict(config.LOCAL_DEVICES["android"]); caps["appium:newCommandTimeout"] = 3600
d = webdriver.Remote(config.LOCAL_APPIUM_URL, options=AppiumOptions().load_capabilities(caps))
def dump(name):
    (out / f"{name}.xml").write_text(d.page_source, encoding="utf-8"); d.save_screenshot(str(out / f"{name}.png")); print("  dumped", name, flush=True)
step = "start"
try:
    email = random_email(); print("EMAIL", email, flush=True)
    s = SignUpScreen(d)
    step = "email+password"; s.reach_password_step(email); s.enter_passwords("Test@123"); s.tap_continue(); time.sleep(2)
    step = "account type"; s.choose_account_type(entity=True)
    step = "legal name"; s.enter_legal_name("John", "Smith")
    step = "phone"; s.enter_phone("1236547899")
    step = "entity info"; s.enter_entity_info("Test Entity", "LLC", "Georgia")
    step = "verify email page"; s.wait_for_verify_email(); print("OK: reached 'Verify your email'", flush=True)
    step = "api verify"; api.verify_email(email); print("OK: verified through the API", flush=True)
    step = "close verify page"; s.close_verify_page()
    step = "login"; s.log_in_after_verification(email, "Test@123")
    step = "pin"; s.set_pin("0000"); s.find(s.DOCS_TITLE); print("OK: PIN set, on documents page", flush=True)
    step = "document upload"; s.upload_entity_document(); time.sleep(2)
    step = "docs continue"; s.click(s.CONTINUE); s.find(s.ADDRESS_TITLE)
    step = "address"; s.enter_address("222333 PEACHTREE PLACE", "Atlanta", "12345"); time.sleep(1); dump("address_done")
    step = "address continue"; s.click(s.CONTINUE); time.sleep(3); dump("after_address")
    step = "tax ids"; s.enter_tax_ids("112223333", "112223333"); time.sleep(1)
    step = "dob picker"; d.execute_script("mobile: clickGesture", {"x": 540, "y": 1330}); time.sleep(2); dump("dob_picker")
except Exception:
    print("FAILED at step:", step, flush=True); traceback.print_exc(limit=3); dump("failed_" + step.replace(" ", "_").replace("+", "_"))
finally:
    d.quit()
