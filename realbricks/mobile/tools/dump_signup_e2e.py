"""Replay the mapped sign-up steps on the LOCAL emulator with a valid password, then dump the screens that follow.
Creates a throwaway yopmail user on staging once the wizard completes account creation.
Run: python -m realbricks.mobile.tools.dump_signup_e2e [N_extra_screens]
"""
import sys, time, json
from pathlib import Path
from appium import webdriver
from appium.options.common import AppiumOptions
from realbricks.mobile import config
from realbricks.mobile.screens.sign_up_screen import SignUpScreen, random_email

out = Path(__file__).resolve().parents[1] / "page_sources" / "android_signup_e2e"
out.mkdir(parents=True, exist_ok=True)
d = webdriver.Remote(config.LOCAL_APPIUM_URL, options=AppiumOptions().load_capabilities(dict(config.LOCAL_DEVICES["android"])))
n = 0


def snap(name):
    global n
    n += 1
    time.sleep(3)
    (out / f"{n:02d}_{name}.xml").write_text(d.page_source, encoding="utf-8")
    d.save_screenshot(str(out / f"{n:02d}_{name}.png"))
    print("saved", f"{n:02d}_{name}", flush=True)


import re
import xml.etree.ElementTree as ET
from appium.webdriver.common.appiumby import AppiumBy as By
from realbricks.test_data.sign_up_data import valid_sign_Up_details as U

MAX_STEPS = int(sys.argv[1]) if len(sys.argv) > 1 else 8
# label keyword -> value (taken from the web suite's test data)
FILL = [("first", U["first_name"]), ("last", U["last_name"]), ("phone", U["number"]), ("mobile", U["number"]),
        ("address", U["residential_address"]), ("street", U["residential_address"]), ("city", U["city"]),
        ("zip", U["zip"]), ("postal", U["zip"]), ("social", U["ssn"]), ("ssn", U["ssn"]),
        ("month", U["month"]), ("day", U["day"]), ("year", U["year"]), ("birth", "02/28/1975")]


def screen_info():
    root = ET.fromstring(d.page_source)
    labels, edits, buttons, last = [], [], [], ""
    idx = 0
    for el in root.iter():
        cls, txt, desc = el.get("class", ""), el.get("text", ""), el.get("content-desc", "")
        if cls.endswith("TextView") and txt.strip():
            labels.append(txt.strip()); last = txt.strip()
        elif cls.endswith("EditText"):
            idx += 1
            edits.append({"i": idx, "label": last, "text": txt, "password": el.get("password") == "true"})
        if desc and (el.get("clickable") == "true" or desc in ("Continue", "Confirm", "Next", "Save", "Submit")) and not cls.endswith("EditText"):
            buttons.append({"desc": desc, "enabled": el.get("enabled") == "true"})
    return labels, edits, buttons


def show(labels, edits, buttons):
    print("   labels :", labels[:14], flush=True)
    print("   inputs :", [(e["i"], e["label"]) for e in edits], flush=True)
    print("   buttons:", [(b["desc"][:40], b["enabled"]) for b in buttons], flush=True)


try:
    email = random_email()
    print("email used:", email, flush=True)
    s = SignUpScreen(d).reach_password_step(email)
    s.enter_passwords("Test@123")
    s.tap_continue()
    time.sleep(4)
    for step_no in range(1, MAX_STEPS + 1):
        snap(f"step{step_no}")
        labels, edits, buttons = screen_info()
        print(f"STEP {step_no}", flush=True)
        show(labels, edits, buttons)
        # fill recognised inputs
        stuck = False
        for e in edits:
            if e["password"]:
                continue
            value = next((v for k, v in FILL if k in e["label"].lower()), None)
            if value is None:
                print("   !! no data for input labelled", repr(e["label"]), "-> stopping", flush=True)
                stuck = True
                break
            box = d.find_elements(By.CLASS_NAME, "android.widget.EditText")[e["i"] - 1]
            box.clear(); box.send_keys(value)
            try: d.hide_keyboard()
            except Exception: pass
        if stuck:
            break
        if edits:
            time.sleep(1)
            labels, edits, buttons = screen_info()   # re-read: Continue enables only after the fields are filled
            snap(f"step{step_no}_filled")
        nxt = next((b for b in buttons if b["desc"] in ("Continue", "Confirm", "Next", "Save", "Submit") and b["enabled"]), None)
        if nxt is None:
            print("   !! no enabled Continue/Confirm button -> stopping", flush=True)
            break
        d.find_element(By.ACCESSIBILITY_ID, nxt["desc"]).click()
        time.sleep(4)
finally:
    d.quit()
