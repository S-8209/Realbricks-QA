"""Dev tool: replay the entity sign-up up to the entity-info screen and dump the dropdowns (page source + png)."""
import sys, time
from pathlib import Path
from appium import webdriver
from appium.options.common import AppiumOptions
from appium.webdriver.common.appiumby import AppiumBy as By
from realbricks.mobile import config
from realbricks.mobile.screens.sign_up_screen import SignUpScreen, random_email

out = Path(__file__).resolve().parents[1] / "page_sources" / "entity_explore"
caps = dict(config.LOCAL_DEVICES["android"]); caps["appium:newCommandTimeout"] = 3600
d = webdriver.Remote(config.LOCAL_APPIUM_URL, options=AppiumOptions().load_capabilities(caps))
def dump(name):
    (out / f"{name}.xml").write_text(d.page_source, encoding="utf-8"); d.save_screenshot(str(out / f"{name}.png")); print("dumped", name, flush=True)
def acc(x): return d.find_element(By.ACCESSIBILITY_ID, x)
try:
    s = SignUpScreen(d); email = random_email(); print("EMAIL", email, flush=True)
    s.reach_password_step(email); s.enter_passwords("Test@123"); s.tap_continue(); time.sleep(3)
    d.find_element(By.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Entity")').click(); time.sleep(1); acc("Continue").click(); time.sleep(3)
    e = d.find_elements(By.CLASS_NAME, "android.widget.EditText"); e[0].send_keys("John"); e[1].send_keys("Smith"); s.hide_keyboard()
    acc("Continue").click(); time.sleep(3)
    e = d.find_elements(By.CLASS_NAME, "android.widget.EditText"); e[0].click(); time.sleep(1); [d.press_keycode(8 + int(c) - 1 if c != "0" else 7) for c in "1236547899"]
    def cont_ok(): return d.find_element(By.ACCESSIBILITY_ID, "Continue").get_attribute("clickable")
    print("after typing:", cont_ok(), flush=True)
    for name, (x, y) in {"blank_mid": (540, 1850), "title": (540, 385), "consent_text": (575, 900), "checkbox": (100, 760), "blank_top": (540, 200)}.items():
        d.execute_script("mobile: clickGesture", {"x": x, "y": y}); time.sleep(1.2)
        print(name, "-> clickable:", cont_ok(), flush=True)
        if cont_ok() == "true": break
    acc("Continue").click(); time.sleep(3); dump("entity_info")
    d.find_element(By.XPATH, "(//android.widget.EditText)[1]").send_keys("Test Entity"); s.hide_keyboard()
    d.find_element(By.ACCESSIBILITY_ID, "Select Entity Type").click(); time.sleep(3)
    for how, val in [(By.ANDROID_UIAUTOMATOR, 'new UiSelector().text("LLC")'), (By.ANDROID_UIAUTOMATOR, 'new UiSelector().textContains("LLC")'),
                     (By.ANDROID_UIAUTOMATOR, 'new UiSelector().descriptionContains("LLC")'), (By.XPATH, "//*[contains(@text,'LLC') or contains(@content-desc,'LLC')]")]:
        found = d.find_elements(how, val); print("find", val[:55], "->", len(found), flush=True)
        if found: found[0].click(); break
    else:
        d.execute_script("mobile: clickGesture", {"x": 540, "y": 1436}); print("clicked by coordinates", flush=True)
    time.sleep(1.5); dump("entity_type_chosen")
    d.find_element(By.XPATH, "(//android.widget.EditText)[2]").send_keys("Georgia"); s.hide_keyboard(); time.sleep(1.5); dump("state_typed")
    print("continue clickable:", d.find_element(By.ACCESSIBILITY_ID, "Continue").get_attribute("clickable"), flush=True)
finally:
    d.quit()
