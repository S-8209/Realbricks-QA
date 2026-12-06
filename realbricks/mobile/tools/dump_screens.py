"""Capture page source + screenshot of each app screen on BrowserStack, to harvest locators.

Run:  python -m realbricks.mobile.tools.dump_screens [android|ios]
Output: realbricks/mobile/page_sources/<platform>/<NN_name>.xml / .png
The first screens are dumped without interaction (no locators needed yet).
Pass --steps to keep going after a manual-free automated attempt (see TAP_SEQUENCE).
"""
import sys, time, json
from pathlib import Path
from appium import webdriver
from appium.options.common import AppiumOptions
from realbricks.mobile import config

platform = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "android"
out = Path(__file__).resolve().parents[1] / "page_sources" / platform
out.mkdir(parents=True, exist_ok=True)

caps = dict(config.DEVICES[platform])
caps["bstack:options"] = {
    "userName": config.BS_USER, "accessKey": config.BS_KEY,
    "projectName": "Realbricks", "buildName": "Locator discovery", "sessionName": "dump_screens",
}
driver = webdriver.Remote(config.BS_HUB_URL, options=AppiumOptions().load_capabilities(caps))
n = 0


def snap(name):
    global n
    n += 1
    time.sleep(2)
    (out / f"{n:02d}_{name}.xml").write_text(driver.page_source, encoding="utf-8")
    driver.save_screenshot(str(out / f"{n:02d}_{name}.png"))
    print(f"saved {n:02d}_{name}")


try:
    snap("launch")
    print("contexts:", driver.contexts)
    from appium.webdriver.common.appiumby import AppiumBy
    # Dismiss the Android notification permission dialog if shown
    try:
        driver.find_element(AppiumBy.ID, "com.android.permissioncontroller:id/permission_deny_button").click()
    except Exception:
        pass
    snap("home_logged_out")
    print("contexts:", driver.contexts)
    # Open the login screen (try native text first)
    for loc in [(AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Log in")'),
                (AppiumBy.XPATH, '//*[@text="Log in" or @content-desc="Log in"]')]:
        try:
            driver.find_element(*loc).click()
            break
        except Exception as e:
            print("login tap failed:", loc[1])
    snap("login")
    from realbricks.Configs.constants import QA_USER
    driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Sign in with email").click()
    snap("login_email_form")
    fields = driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.EditText")
    print("edit fields:", len(fields))
    if len(fields) >= 2:
        fields[0].send_keys(QA_USER["email"])
        fields[1].send_keys(QA_USER["password"])
        try:
            driver.hide_keyboard()
        except Exception:
            pass
        snap("login_email_form_filled")
        for loc in [(AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().description("Log in")'),
                    (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Log in")'),
                    (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().description("Continue")')]:
            try:
                driver.find_element(*loc).click(); print("submitted via", loc[1]); break
            except Exception:
                pass
        snap("after_submit")
        time.sleep(3)
        snap("after_submit_3s")
        # ---- PIN ----
        pin_fields = [f for f in driver.find_elements(AppiumBy.CLASS_NAME, "android.widget.EditText")]
        print("pin edit fields:", len(pin_fields))
        pin_fields[0].send_keys("0000")   # first EditText is the hidden input driving the 4 boxes
        snap("pin_filled")
        try:
            driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Confirm").click()
        except Exception as e:
            print("confirm tap failed", e)
        time.sleep(2)
        for rid in ("permission_deny_button",):
            try:
                driver.find_element(AppiumBy.ID, "com.android.permissioncontroller:id/" + rid).click()
            except Exception:
                pass
        snap("after_pin")
        time.sleep(4)
        snap("home_logged_in")
        for tab in ["Initial Offerings", "Market"]:
            try:
                driver.find_element(AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().text("{tab}")').click()
                snap("tab_" + tab.replace(" ", "_"))
            except Exception as e:
                print("tab failed", tab)
        try:
            driver.find_element(AppiumBy.ACCESSIBILITY_ID, "More").click()
            snap("more")
        except Exception:
            print("more failed")
finally:
    driver.execute_script("browserstack_executor: " + json.dumps(
        {"action": "setSessionStatus", "arguments": {"status": "passed", "reason": "dump"}}))
    driver.quit()
