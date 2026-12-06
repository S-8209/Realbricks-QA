import os
from dotenv import load_dotenv

load_dotenv()

# ── URLs ─────────────────────────────────────────────────────────────────────
API_BASE_URL = "https://staging-backend.realbricks.com"
BASE_URL                = "https://www.staging-fe.realbricks.com"
INITIAL_MARKETPLACE_URL = "https://www.staging-fe.realbricks.com/marketplace/initial"
SIGN_UP_URL             = f"{BASE_URL}/sign-up"
LOGIN_URL               = f"{BASE_URL}/login"
PORTFOLIO_URL           = f"{BASE_URL}/portfolio"
YOPMAIL_URL             = "https://yopmail.com/"
SUCCESS_SIGN_UP_URL     = f"{BASE_URL}/sign-up/activation"
ONBOARDING_SUCCESS_URL  = f"{BASE_URL}/sign-up/linkbank?utm_source=onboarding&utm_medium=web&utm_content=onboarding_complete"

# ── Timeouts (ms) ────────────────────────────────────────────────────────────
TIMEOUT_SHORT  = 15_000
TIMEOUT_MEDIUM = 30_000
TIMEOUT_LONG   = 60_000

# ── Defaults ─────────────────────────────────────────────────────────────────
DEFAULT_EMAIL    = os.getenv("DEFAULT_TEST_EMAIL")
DEFAULT_PIN      = "0000"
DEFAULT_PASSWORD = os.getenv("DEFAULT_TEST_PASSWORD")
DEFAULT_AMOUNT   = "100"

# ── Users ────────────────────────────────────────────────────────────────────
QA_USER = {
    "email"   : os.getenv("QA_USER_EMAIL"),
    "password": os.getenv("QA_USER_PASSWORD"),
    "pin"     : DEFAULT_PIN,
}

FORGET_PASSWORD_USER = {
    "email"   : os.getenv("FORGET_PW_USER_EMAIL"),
    "password": os.getenv("FORGET_PW_USER_PASSWORD"),
    "pin"     : DEFAULT_PIN,
}

NEW_USER = {
    "email"   : os.getenv("NEW_USER_EMAIL"),
    "password": os.getenv("NEW_USER_PASSWORD"),
    "pin"     : DEFAULT_PIN,
}

# Brand-new account with no orders and no assets (empty Portfolio page)
EMPTY_PORTFOLIO_USER = {
    "email": os.getenv("EMPTY_PORTFOLIO_USER_EMAIL"),
    "password": os.getenv("EMPTY_PORTFOLIO_USER_PASSWORD"),
    "pin": QA_USER["pin"],
}

B_T_USER = {
    "email"   : os.getenv("BT_USER_EMAIL"),
    "password": os.getenv("BT_USER_PASSWORD"),
    "pin"     : DEFAULT_PIN,
}

Insufficient_balance_user = {
    "email"   : os.getenv("INSUFFICIENT_BALANCE_USER_EMAIL"),
    "password": os.getenv("INSUFFICIENT_BALANCE_USER_PASSWORD"),
    "pin"     : DEFAULT_PIN,
}

SPARE_SECONDARY_USER = {
    "email": os.getenv("SPARE_SECONDARY_USER_EMAIL"),
    "password": os.getenv("SPARE_SECONDARY_USER_PASSWORD"),
    "pin": DEFAULT_PIN,
}

# Holds Woodside shares; used by the Secondary Market sell smoke test (places a real ask)
SELLER_USER = {
    "email": os.getenv("SELLER_USER_EMAIL"),
    "password": os.getenv("SELLER_USER_PASSWORD"),
    "pin": DEFAULT_PIN,
}


# ── API test account ──────────────────────────────────────────────────────────
API_TEST_EMAIL    = os.getenv("API_TEST_EMAIL")
API_TEST_PASSWORD = os.getenv("API_TEST_PASSWORD")

# ── Banks ────────────────────────────────────────────────────────────────────
BANKS = ["Chase", "Bank of America", "Wells Fargo"]

# ── Share types ───────────────────────────────────────────────────────────────
SHARE_TYPE_MAX       = "max"
SHARE_TYPE_CUSTOM    = "custom"
SHARE_TYPE_POPULAR   = "popular"
SHARE_TYPE_SUGGESTED = "suggested"
BEST_ASK             = "lowest_ask"
BEST_BID             = "highest_bid"
LAST_PRICE           = "last_price"
ALL_SHARES           = "all"
INITIAL_SHARE_PRICE  = 10
PLATFORM_FEE         = 2.5
SHARE_TYPE_EMPTY     = ""

share_options = [
    (SHARE_TYPE_CUSTOM, 1),
    (SHARE_TYPE_MAX, None),
    (SHARE_TYPE_POPULAR, None),
    (ALL_SHARES, None),
]

# ── Payment types ─────────────────────────────────────────────────────────────
PAYMENT_WALLET = "wallet"
PAYMENT_BANK   = "bank"

# ── Success messages ──────────────────────────────────────────────────────────
SUCCESS_TRANSFER_MESSAGE = "Transfer request created successfully. Your transaction will execute on Admin approval"
SUCCESS_INVESTOR_HEADING = "You're an investor!"
UPLOAD_ID = os.getenv("UPLOAD_ID_PATH")

# ── Admin panel API ───────────────────────────────────────────────────────────
ADMIN_API_BASE_URL = "https://staging-adminpanel.realbricks.com"
ADMIN_EMAIL        = os.getenv("ADMIN_EMAIL")
ADMIN_PASSWORD     = os.getenv("ADMIN_PASSWORD")   # value as sent by the admin login request
ADMIN_TOKEN        = os.getenv("ADMIN_TOKEN")      # optional: skips login when set

# ── Transaction filters ────────────────────────────────────────────────────────
TRANSACTION_TYPES = ["All", "Withdrawal", "Deposit", "IPO"]
TIME_PERIODS      = ["Last 7 days", "Last 30 days", "All time"]
SHARE_TYPES       = ["All", "IPO", "Secondary"]

TIME_PERIODS_7        = "Last 7 days"
TIME_PERIODS_30       = "Last 30 days"
TIME_PERIODS_ALL_TIME = "All time"

TRANSACTION_TYPE_ALL            = "All"
TRANSACTION_TYPE_PRIMARY_BUY    = "Buy"
TRANSACTION_TYPE_SECONDARY_BUY  = "Buy"
TRANSACTION_TYPE_SECONDARY_SELL = "Sell"
TRANSACTION_TYPE_DIVIDEND       = "Dividend"
TRANSACTION_TYPE_WITHDRAWAL     = "Withdrawal"
TRANSACTION_TYPE_DEPOSIT        = "Deposit"

SHARE_TYPE_FILTER_ALL       = "All"
SHARE_TYPE_FILTER_PRIMARY   = "Primary"
SHARE_TYPE_FILTER_SECONDARY = "Secondary"

# ── Transaction status / trade types ───────────────────────────────────────────
VALID_TRANSACTION_STATUSES = ["Completed", "Pending", "Failed", "Cancelled"]

VALID_TRADE_TYPES = [
    "Buy - Primary Market (Initial Offering)",
    "Buy - Secondary Market",
    "Sell - Secondary Market",
    "Dividend",
    "Net Proceeds",
]

BALANCE_TRANSACTION_NO_DATA_MESSAGE           = "No transactions found"
BALANCE_TRANSACTION_FILTER_NO_RESULTS_MESSAGE = "Applied filters have no transactions"

VALID_ENTITY_TYPES = [
    "Revocable Trust",
    "Irrevocable Trust",
    "Limited Partnership",
    "LLC",
    "Corporation",
]
ENTITY_NAME_MAX_LENGTH = 120