"""Mobile (Appium + BrowserStack) configuration. All secrets come from env / .env."""
import os
from dotenv import load_dotenv

load_dotenv()

BS_USER = os.getenv("BROWSERSTACK_USERNAME") or os.getenv("BROWSERSTACK_USER")
BS_KEY = os.getenv("BROWSERSTACK_ACCESS_KEY") or os.getenv("BROWSERSTACK_KEY")
BS_HUB_URL = "https://hub.browserstack.com/wd/hub"

# App uploaded to BrowserStack, e.g. bs://<hash> or a custom_id
ANDROID_APP = os.getenv("BS_ANDROID_APP")
IOS_APP = os.getenv("BS_IOS_APP")

# Default device matrix (override with --platform / MOBILE_DEVICE env)
DEVICES = {
    "android": {
        "platformName": "android",
        "appium:deviceName": os.getenv("BS_ANDROID_DEVICE", "Samsung Galaxy S24"),
        "appium:platformVersion": os.getenv("BS_ANDROID_VERSION", "14.0"),
        "appium:automationName": "UiAutomator2",
        "appium:autoGrantPermissions": True,   # avoids the notification-permission dialog
        "appium:app": ANDROID_APP,
    },
    "ios": {
        "platformName": "ios",
        "appium:deviceName": os.getenv("BS_IOS_DEVICE", "iPhone 15"),
        "appium:platformVersion": os.getenv("BS_IOS_VERSION", "17"),
        "appium:automationName": "XCUITest",
        "appium:app": IOS_APP,
    },
}

# ── Local target (emulator / USB device through a local Appium server) ─────────
# Select with `--target local` or MOBILE_TARGET=local. Default target is browserstack.
DEFAULT_TARGET = os.getenv("MOBILE_TARGET", "browserstack").lower()
LOCAL_APPIUM_URL = os.getenv("LOCAL_APPIUM_URL", "http://127.0.0.1:4723")
LOCAL_DEVICES = {
    "android": {
        "platformName": "android",
        "appium:automationName": "UiAutomator2",
        "appium:deviceName": os.getenv("LOCAL_ANDROID_DEVICE", "emulator"),
        "appium:appPackage": os.getenv("LOCAL_ANDROID_PACKAGE", "com.realbricks.stagingnew"),
        "appium:appActivity": os.getenv("LOCAL_ANDROID_ACTIVITY", "com.realbricks.MainActivity"),
        "appium:autoGrantPermissions": True,
        "appium:noReset": False,       # clear app data at the start of each session -> logged out, clean state
        "appium:newCommandTimeout": 300,
    },
}
# Optional: install this APK first instead of using the app already on the device
LOCAL_ANDROID_APK = os.getenv("LOCAL_ANDROID_APK")
# Optional: pin a specific device/emulator when several are connected (adb devices)
LOCAL_ANDROID_UDID = os.getenv("LOCAL_ANDROID_UDID")

IMPLICIT_WAIT = 0          # use explicit waits only
EXPLICIT_WAIT = int(os.getenv("MOBILE_WAIT", "20"))
COLD_START_WAIT = int(os.getenv("MOBILE_COLD_START_WAIT", "60"))   # first screen after app (re)start
