"""RECORD MODE: replay the mapped sign-up steps on the local emulator up to the phone step, then leave the
phone to a human. Every time the visible screen changes, save its page source + screenshot, so the remaining
steps can be mapped from what the human actually did.
Stop: create the file given by STOP_FILE (or wait for the time limit).
Run: python -m realbricks.mobile.tools.record_signup
"""
import hashlib, os, re, sys, time
from pathlib import Path
import xml.etree.ElementTree as ET
from appium import webdriver
from appium.options.common import AppiumOptions
from appium.webdriver.common.appiumby import AppiumBy as By
from realbricks.mobile import config
from realbricks.mobile.screens.sign_up_screen import SignUpScreen, random_email

STOP_FILE = os.getenv("STOP_FILE", "/tmp/stop_recording")
LIMIT_S = int(os.getenv("RECORD_MINUTES", "30")) * 60
out = Path(__file__).resolve().parents[1] / "page_sources" / "android_signup_recorded"
out.mkdir(parents=True, exist_ok=True)
caps = dict(config.LOCAL_DEVICES["android"]); caps["appium:newCommandTimeout"] = 3600
d = webdriver.Remote(config.LOCAL_APPIUM_URL, options=AppiumOptions().load_capabilities(caps))


def signature(src):
    root = ET.fromstring(src)
    items = sorted({(e.get("text") or e.get("content-desc") or "").strip() for e in root.iter() if (e.get("text") or e.get("content-desc"))})
    pkg = root.find(".//*[@package]").get("package") if root.find(".//*[@package]") is not None else ""
    return hashlib.md5((pkg + "|".join(items)).encode()).hexdigest()


def hide():
    try: d.hide_keyboard()
    except Exception: pass


try:
    email = random_email()
    print("EMAIL:", email, flush=True)
    s = SignUpScreen(d).reach_password_step(email); s.enter_passwords("Test@123"); s.tap_continue(); time.sleep(3)
    d.find_element(By.ACCESSIBILITY_ID, "Continue").click(); time.sleep(3)                       # account type: Individual
    e = d.find_elements(By.CLASS_NAME, "android.widget.EditText"); e[0].send_keys("John"); e[1].send_keys("Smith"); hide()
    d.find_element(By.ACCESSIBILITY_ID, "Continue").click(); time.sleep(3)                       # legal name -> phone step
    print("READY: the phone screen is up. Continue by hand on the emulator; recording screens.", flush=True)
    last, n, t0 = None, 0, time.time()
    while time.time() - t0 < LIMIT_S and not os.path.exists(STOP_FILE):
        try:
            src = d.page_source
            sig = signature(src)
            if sig != last:
                time.sleep(1.5)                                # let the screen settle, then capture
                src = d.page_source; sig = signature(src)
                n += 1; last = sig
                (out / f"{n:02d}.xml").write_text(src, encoding="utf-8")
                d.save_screenshot(str(out / f"{n:02d}.png"))
                print(f"RECORDED screen {n}", flush=True)
        except Exception as ex:
            print("poll error:", str(ex)[:100], flush=True)
        time.sleep(2)
finally:
    print("recording stopped", flush=True)
    d.quit()
