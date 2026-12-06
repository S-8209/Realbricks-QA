import os
import json
import logging
import pytest
from appium import webdriver
from appium.options.common import AppiumOptions
from realbricks.mobile import config

logger = logging.getLogger(__name__)


def pytest_addoption(parser):
    parser.addoption("--platform", default="android", choices=["android", "ios"],
                     help="Mobile platform")
    parser.addoption("--target", default=config.DEFAULT_TARGET, choices=["browserstack", "local"],
                     help="Where to run: BrowserStack cloud devices, or a local emulator/USB device "
                          "through a local Appium server (default: $MOBILE_TARGET or browserstack)")


@pytest.fixture(scope="session")
def platform(request):
    return request.config.getoption("--platform")


@pytest.fixture(scope="session")
def target(request):
    return request.config.getoption("--target")


def _local_driver(platform):
    if platform not in config.LOCAL_DEVICES:
        pytest.skip(f"--target local has no {platform} setup yet (Android only)")
    caps = dict(config.LOCAL_DEVICES[platform])
    if config.LOCAL_ANDROID_UDID:
        caps["appium:udid"] = config.LOCAL_ANDROID_UDID
    if config.LOCAL_ANDROID_APK:
        caps["appium:app"] = config.LOCAL_ANDROID_APK
    options = AppiumOptions().load_capabilities(caps)
    try:
        drv = webdriver.Remote(config.LOCAL_APPIUM_URL, options=options)
    except Exception as e:
        pytest.fail(f"Could not start a local Appium session at {config.LOCAL_APPIUM_URL}. "
                    f"Is the Appium server running and the emulator/device connected (adb devices)? {str(e)[:300]}")
    logger.info(f"Local Appium session {drv.session_id} ({platform})")
    return drv


@pytest.fixture(scope="function")
def driver(request, platform, target):
    if target == "local":
        drv = _local_driver(platform)
        yield drv
        drv.quit()
        return
    if not (config.BS_USER and config.BS_KEY):
        pytest.skip("BROWSERSTACK_USERNAME / BROWSERSTACK_ACCESS_KEY not set")
    caps = dict(config.DEVICES[platform])
    if not caps.get("appium:app"):
        pytest.skip(f"No BrowserStack app id set for {platform} (BS_{platform.upper()}_APP)")
    caps["bstack:options"] = {
        "userName": config.BS_USER,
        "accessKey": config.BS_KEY,
        "projectName": "Realbricks",
        "buildName": "Realbricks Mobile",
        "sessionName": request.node.name,
        "debug": True,
        "networkLogs": os.getenv("BS_NETWORK_LOGS", "false").lower() == "true",   # paid-plan feature
    }
    geo = os.getenv("BS_GEO_LOCATION", "").strip()
    if geo:   # paid-plan feature, e.g. BS_GEO_LOCATION=IN
        caps["bstack:options"]["geoLocation"] = geo
    options = AppiumOptions().load_capabilities(caps)
    drv = webdriver.Remote(config.BS_HUB_URL, options=options)
    logger.info(f"BrowserStack session {drv.session_id} ({platform})")
    yield drv
    # Report pass/fail to the BrowserStack dashboard
    rep = getattr(request.node, "rep_call", None)
    status = "passed" if rep is not None and rep.passed else "failed"
    reason = "" if status == "passed" else (str(rep.longrepr)[:200] if rep else "setup failed")
    drv.execute_script("browserstack_executor: " + json.dumps(
        {"action": "setSessionStatus", "arguments": {"status": status, "reason": reason}}))
    drv.quit()


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


# ── Logged-in / user fixtures ─────────────────────────────────────────────────
from realbricks.Configs.constants import QA_USER, NEW_USER
from realbricks.mobile.screens.login_screen import LoginScreen

DEFAULT_PIN = "0000"


@pytest.fixture
def logged_in_driver(driver):
    """Driver already logged in as QA_USER (has a bank + balance)."""
    LoginScreen(driver).login_full(QA_USER["email"], QA_USER["password"], DEFAULT_PIN)
    assert LoginScreen(driver).is_logged_in(), "Login failed in fixture"
    return driver


@pytest.fixture
def new_user_driver(driver):
    """Driver logged in as a user with NO bank linked (NEW_USER_EMAIL/PASSWORD must be a fresh account)."""
    LoginScreen(driver).login_full(NEW_USER["email"], NEW_USER["password"], DEFAULT_PIN)
    assert LoginScreen(driver).is_logged_in(), "Login failed in fixture"
    return driver
