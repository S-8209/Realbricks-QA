"""Inputs and expected inline messages for the Profile page validation tests.

Each case is (field id, value, expected message). Messages are the app's current wording on staging.
"""

# ── Address form (ids: address, aptNumber, city, zipcode) ──────────────────────
ADDRESS_LENGTH_MSG = "Please provide a valid residential address value. Residential address length should be between 2 and 49."
CITY_LENGTH_MSG = "Please provide a valid city value. City length should be between 2 and 35."
APT_LENGTH_MSG = "Please provide a valid apartment number value. Apartment number length should be between 1 and 32."

ADDRESS_INVALID = [
    ("address", "",               "Please enter Residential address"),
    ("address", "A",              ADDRESS_LENGTH_MSG),
    ("address", "x" * 50,         ADDRESS_LENGTH_MSG),
    ("address", "12 Main St @#$", "Please enter Residential address"),
    ("city",    "A",              CITY_LENGTH_MSG),
    ("city",    "x" * 36,         CITY_LENGTH_MSG),
    ("city",    "",               "Enter a valid City."),
    ("city",    "At1anta",        "Enter a valid City."),
    ("zipcode", "",               "Please enter a valid zip code."),
    ("zipcode", "1234",           "Please enter a valid zip code."),
    ("zipcode", "123456",         "Please enter a valid zip code."),
    ("aptNumber", "y" * 33,       APT_LENGTH_MSG),
]

# Values on the boundary that must be accepted: no message, Save enabled
ADDRESS_VALID = [
    ("address",   "x" * 49),
    ("address",   "AB"),
    ("city",      "x" * 35),
    ("city",      "Ab"),
    ("zipcode",   "30301"),
    ("aptNumber", "y" * 32),
    ("aptNumber", "4B"),
]

# ── Identification form (ids: month, day, year, ssm) ───────────────────────────
MONTH_FORMAT_MSG = "Please enter month in format MM"
DAY_FORMAT_MSG = "Please enter date in format DD"
YEAR_FORMAT_MSG = "Please enter year in format YYYY"
SSN_MSG = "Enter a valid SSN"

IDENTIFICATION_INVALID = [
    ("month", "13",  "Please enter valid month"),
    ("month", "00",  "Please enter valid month"),
    ("month", "1",   MONTH_FORMAT_MSG),
    ("month", "",    MONTH_FORMAT_MSG),
    ("month", "ab",  MONTH_FORMAT_MSG),
    ("day",   "32",  "Please enter valid day."),
    ("day",   "00",  "Please enter valid day."),
    ("day",   "1",   DAY_FORMAT_MSG),
    ("day",   "",    DAY_FORMAT_MSG),
    ("year",  "19",  YEAR_FORMAT_MSG),
    ("year",  "",    YEAR_FORMAT_MSG),
    ("year",  "1800", "You must be under the age of 120."),
    ("year",  "2015", "You must be 18 year old or above"),
    ("year",  "2099", "You must be 18 year old or above"),
    ("ssm",   "",            SSN_MSG),
    ("ssm",   "123",         SSN_MSG),
    ("ssm",   "123-45-678",  SSN_MSG),
    ("ssm",   "000-00-0000", SSN_MSG),
    ("ssm",   "abc-de-fghi", SSN_MSG),
]

IDENTIFICATION_VALID = [
    ("month", "12"),
    ("day",   "31"),
    ("year",  "1990"),
    ("ssm",   "112-22-3334"),    # differs from the value on file: Save stays disabled until something changes
]

# ── Personal form (ids: email, phoneNumber; the legal name is read-only) ──────
EMAIL_MSG = "Enter a valid email address."

PERSONAL_INVALID = [
    ("email", "",          EMAIL_MSG),
    ("email", "user@",     EMAIL_MSG),
    ("email", "@x.com",    EMAIL_MSG),
    ("email", "a b@x.com", EMAIL_MSG),
    ("email", "user@x",    EMAIL_MSG),
    ("phoneNumber", "",    "Please enter phone number"),
    ("phoneNumber", "123", "Phone number must be at least 10 digits."),
]

# ── Change password ────────────────────────────────────────────────────────────
WRONG_CURRENT_PASSWORD = "Wrong@1234"
WRONG_CURRENT_PASSWORD_MSG = "Please enter a valid password."
PASSWORD_RULE_MSG = "Ensure your password is between 8 and 20 characters long"
PASSWORD_SPACE_MSG = "Password contains invalid spaces"

WEAK_NEW_PASSWORDS = [
    ("too_short",       "Ab1@"),
    ("lowercase_only",  "abcdefgh"),
    ("uppercase_only",  "ABCDEFGH"),
    ("no_special_char", "Abcdefg1"),
    ("no_digit",        "Abcdefg@"),
    ("over_20_chars",   "Aa1@" + "x" * 20),
]
VALID_NEW_PASSWORD = "Valid@1234"


# ── What the Profile page should display for the QA user ───────────────────────
# The QA account was created from the sign-up base user, so its details come from there.
from datetime import datetime
from realbricks.test_data.sign_up_data import _BASE_USER

EXPECTED_PROFILE = {
    "First name": _BASE_USER["first_name"],
    "Last name": _BASE_USER["last_name"],
    "Street address": _BASE_USER["residential_address"],
    "Postal code": _BASE_USER["zip"],
    "City": _BASE_USER["city"],
    "Country": "United States",
    "Citizenship status": "US Citizen Or Permanent Resident",
    "Date of birth": datetime(int(_BASE_USER["year"]), int(_BASE_USER["month"]), int(_BASE_USER["day"])).strftime("%b %d, %Y"),
}
SSN_LAST_DIGITS = _BASE_USER["ssn"][-3:]    # the page masks all but the last three digits, e.g. XXX-XX-X333
PHONE_FORMAT = r"\(\d{3}\) \d{3}-\d{4}"

# ── Navigation ─────────────────────────────────────────────────────────────────
ACCOUNT_MENU = [
    ("Balances & Transactions", "/account/transactions"),
    ("Payment Methods",         "/account/payment"),
    ("Documents",               "/account/documents"),
    ("Settings",                "/account/settings"),
    ("Help Center",             "/account/help-center"),
    ("Legal",                   "/account/legal"),
    ("Referral Program",        "/account/affiliate-program"),
]

# ── Save round trip: the apartment number is the least sensitive editable field ─
ROUND_TRIP_APARTMENT = "9Z"
CODE_SENT_MSG = "Code sent successfully"
