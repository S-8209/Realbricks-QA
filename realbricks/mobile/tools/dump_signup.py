"""Walk the mobile Sign Up wizard one step at a time (stops after the email step).
Run: python -m realbricks.mobile.tools.dump_signup
"""
import json, time, random
from pathlib import Path
from appium import webdriver
from appium.options.common import AppiumOptions
from appium.webdriver.common.appiumby import AppiumBy as By
from realbricks.mobile import config

out = Path(__file__).resolve().parents[1] / "page_sources" / "android_signup_password"
out.mkdir(parents=True, exist_ok=True)
caps = dict(config.DEVICES["android"])
caps["bstack:options"] = {"userName": config.BS_USER, "accessKey": config.BS_KEY, "projectName": "Realbricks",
                          "buildName": "Locator discovery signup", "sessionName": "dump_signup"}
d = webdriver.Remote(config.BS_HUB_URL, options=AppiumOptions().load_capabilities(caps))
d.implicitly_wait(12)
n = 0


def snap(name):
    global n
    n += 1
    time.sleep(2)
    (out / f"{n:02d}_{name}.xml").write_text(d.page_source, encoding="utf-8")
    d.save_screenshot(str(out / f"{n:02d}_{name}.png"))
    print("saved", f"{n:02d}_{name}", flush=True)


def edits(): return d.find_elements(By.CLASS_NAME, "android.widget.EditText")
def hide():
    try: d.hide_keyboard()
    except Exception: pass
def step(label, fn):
    try: fn()
    except Exception as e: print(f"STEP FAILED [{label}]: {str(e)[:150]}", flush=True)


try:
    d.find_element(By.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Sign Up")').click()
    d.find_element(By.ACCESSIBILITY_ID, "Continue with Email").click()
    time.sleep(2)
    snap("email_step_empty")
    def to_password_step():
        e = edits()[0]; e.clear(); e.send_keys(f"sl{random.randint(1,200000)}@yopmail.com"); hide(); time.sleep(1)
        d.find_element(By.ACCESSIBILITY_ID, "Continue").click(); time.sleep(4)
        snap("password_step_empty")
    step("to password", to_password_step)
    def try_pw(pw, confirm, name):
        e = edits(); e[0].clear(); e[0].send_keys(pw); e[1].clear(); e[1].send_keys(confirm); hide(); time.sleep(1)
        snap(name + "_typed")
        c = d.find_element(By.ACCESSIBILITY_ID, "Continue")
        print(name, "continue enabled:", c.is_enabled(), flush=True)
        if c.is_enabled():
            c.click(); time.sleep(2); snap(name + "_after_continue")
            # if it advanced (valid by mistake) stop immediately
            if len(edits()) != 2: raise SystemExit("advanced past password step, stopping")
    # NOTE: never submits a VALID password, so the wizard never moves on.
    step("pw short", lambda: try_pw("Test", "Test", "pw_short"))
    step("pw digits", lambda: try_pw("12345", "12345", "pw_digits"))
    step("pw too long", lambda: try_pw("estassword@12345678", "estassword@12345678", "pw_too_long"))
    step("pw mismatch", lambda: try_pw("Test@123", "Test@124", "pw_mismatch"))
finally:
    d.execute_script("browserstack_executor: " + json.dumps({"action": "setSessionStatus", "arguments": {"status": "passed", "reason": "dump"}}))
    d.quit()
