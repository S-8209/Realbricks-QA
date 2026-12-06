"""Second locator pass: login error states, Account/Payment Methods, Initial Offerings buy flow (stops before placing an order).
Run: python -m realbricks.mobile.tools.dump_flows
"""
import json, time
from pathlib import Path
from appium import webdriver
from appium.options.common import AppiumOptions
from appium.webdriver.common.appiumby import AppiumBy as By
from realbricks.mobile import config
from realbricks.Configs.constants import QA_USER

out = Path(__file__).resolve().parents[1] / "page_sources" / "android_flows"
out.mkdir(parents=True, exist_ok=True)
caps = dict(config.DEVICES["android"])
caps["bstack:options"] = {"userName": config.BS_USER, "accessKey": config.BS_KEY,
                          "projectName": "Realbricks", "buildName": "Locator discovery 2", "sessionName": "dump_flows"}
d = webdriver.Remote(config.BS_HUB_URL, options=AppiumOptions().load_capabilities(caps))
d.implicitly_wait(12)   # screens render asynchronously
n = 0


def snap(name):
    global n
    n += 1
    time.sleep(2)
    (out / f"{n:02d}_{name}.xml").write_text(d.page_source, encoding="utf-8")
    d.save_screenshot(str(out / f"{n:02d}_{name}.png"))
    print("saved", f"{n:02d}_{name}", flush=True)


def desc(x): return (By.ANDROID_UIAUTOMATOR, f'new UiSelector().description("{x}")')
def text(x): return (By.ANDROID_UIAUTOMATOR, f'new UiSelector().text("{x}")')
def edits(): return d.find_elements(By.CLASS_NAME, "android.widget.EditText")


def step(label, fn):
    try:
        fn()
    except Exception as e:
        print(f"STEP FAILED [{label}]: {str(e)[:120]}", flush=True)


def fill_form(email, pw):
    e = edits()
    e[0].clear(); e[0].send_keys(email) if email else None
    e[1].clear(); e[1].send_keys(pw) if pw else None
    try: d.hide_keyboard()
    except Exception: pass


try:
    d.find_element(*desc("Log in")).click()
    d.find_element(*desc("Sign in with email")).click()
    snap("form_empty")
    # invalid email
    step("bad email", lambda: (fill_form("test@", QA_USER["password"]), d.find_element(*desc("Continue")).click(), snap("err_invalid_email")))
    # wrong password
    step("wrong pw", lambda: (fill_form("sm100@yopmail.com", "Test@1233"), d.find_element(*desc("Continue")).click(), snap("err_wrong_password")))
    # good creds, wrong PIN
    def wrong_pin():
        fill_form(QA_USER["email"], QA_USER["password"])
        d.find_element(*desc("Continue")).click(); time.sleep(3)
        edits()[0].send_keys("1211"); d.find_element(*desc("Confirm")).click(); snap("err_wrong_pin")
    step("wrong pin", wrong_pin)
    def right_pin():
        e = edits(); e[0].clear(); e[0].send_keys("0000"); d.find_element(*desc("Confirm")).click(); time.sleep(4); snap("logged_in")
    step("right pin", right_pin)
    # Account -> payment methods
    step("account", lambda: (d.find_element(*desc("Account")).click(), snap("account")))
    step("payment methods", lambda: (d.find_element(*text("Payment Methods")).click(), snap("payment_methods")))
    step("add new", lambda: (d.find_element(*text("Add new")).click(), snap("add_bank_start")))
    d.back(); d.back()
    # Buy flow: Initial Offerings -> first card -> details
    step("marketplace", lambda: d.find_element(*desc("Marketplace")).click())
    step("IO tab", lambda: (d.find_element(*text("Initial Offerings")).click(), time.sleep(3), snap("io_list")))
    def open_card():
        cards = d.find_elements(By.XPATH, "//android.view.ViewGroup[contains(@content-desc,'Estimated Dividend Yield')]")
        print("cards:", len(cards), flush=True)
        cards[0].click(); time.sleep(3); snap("property_detail")
    step("open card", open_card)
    step("scroll", lambda: (d.execute_script("mobile: scrollGesture", {"left": 200, "top": 800, "width": 600, "height": 1000, "direction": "down", "percent": 1.0}), snap("property_detail_scrolled")))
    step("buy now", lambda: (d.find_element(By.XPATH, "//*[contains(@content-desc,'Buy') or contains(@text,'Buy')]").click(), time.sleep(2), snap("after_buy_now")))
    def pin_if_asked():
        if d.find_elements(By.XPATH, "//*[@text='Enter your 4-digit PIN']"):
            edits()[0].send_keys("0000"); d.find_element(*desc("Confirm")).click(); time.sleep(3)
        snap("buy_screen")
    step("buy pin", pin_if_asked)
    step("share 1", lambda: (edits()[0].send_keys("1"), time.sleep(1), snap("buy_share_1")))
    step("preview", lambda: (d.find_element(By.XPATH, "//*[contains(@content-desc,'Preview') or contains(@text,'Preview')]").click(), time.sleep(2), snap("preview_order")))
    # NOTE: deliberately stops here; no order is placed.
finally:
    d.execute_script("browserstack_executor: " + json.dumps({"action": "setSessionStatus", "arguments": {"status": "passed", "reason": "dump"}}))
    d.quit()
