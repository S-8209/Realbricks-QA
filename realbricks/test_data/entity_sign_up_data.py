"""
Entity/Trust Signup Test Data Fixtures
======================================
Test data dictionaries for Entity/Trust user signup and onboarding.

Mirrors the _BASE_USER pattern from your conftest.py, adding Entity-specific fields.
These fixtures are designed to work with the EntitySignUp page object.

Usage:
    from Configs.entity_signup_test_data import ENTITY_BASE_USER, ENTITY_USER_DIFFERENT_ADDRESS
    
    entity = EntitySignUp(page, user=ENTITY_BASE_USER)
    entity.select_entity_account_type()
    entity.entity_details_with_basic_info()
    # ... rest of test ...

Structure:
    - ENTITY_BASE_USER: Standard Entity/Trust user (same residential & entity address)
    - ENTITY_USER_DIFFERENT_ADDRESS: Entity user with separate business address
    - ENTITY_USER_NO_EIN: Entity user without EIN (optional field)
    - ENTITY_USER_CORPORATION: Entity user as Corporation (not Trust)
    - ENTITY_USER_LLC: Entity user as LLC
"""

# ============================================================================
# Base User Data (Shared with Individual Signup)
# ============================================================================
# This matches your _BASE_USER pattern
_ENTITY_BASE_FIELDS = {
    "first_name":          "John",
    "last_name":           "Smith",
    "number":              "1234567890",
    "email":               "",            # set by default_user fixture in conftest.py
    "password":            "Test@123",
    "pin":                 "0000",
    "confirm_pin":         "0000",
    "month":               "02",
    "day":                 "28",
    "year":                "1975",
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "Alabama",
}


# ============================================================================
# Entity Base User (Same Residential & Entity Address)
# ============================================================================
ENTITY_BASE_USER = {
    **_ENTITY_BASE_FIELDS,
    
    # ========================================================================
    # Entity-Specific Fields
    # ========================================================================
    "entity_name":              "Smith Family Revocable Trust",
    "entity_type":              "Revocable Trust",
    "state_of_incorporation":   "California",
    
    # ========================================================================
    # Address (Residential = Entity)
    # ========================================================================
    "residential_address": "222333 PEACHTREE PLACE",
    "city":                "Atlanta",
    "state":               "Georgia",
    "zip":                 "12345",
    "same_as_residential": True,    # Entity address is same as residential
    
    # ========================================================================
    # KYC Details
    # ========================================================================
    "ssn":                 "11-222-3333",
    "ein":                 "12-3456789",   # Optional field
    
    # ========================================================================
    # Documentation
    # ========================================================================
    "doc_type":            "Articles of Incorporation",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User with Different Addresses
# ============================================================================
ENTITY_USER_DIFFERENT_ADDRESS = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "Jane",
    "last_name":               "Doe",
    "entity_name":             "Doe Enterprises LLC",
    "entity_type":             "Limited Liability Company",
    "state_of_incorporation":  "Delaware",
    
    # Residential address
    "residential_address": "100 MAIN AVENUE",
    "city":                "Boston",
    "state":               "Massachusetts",
    "zip":                 "02101",
    
    # Entity address (different from residential)
    "same_as_residential": False,
    "entity_address":      "500 BUSINESS BOULEVARD",
    "entity_city":         "Chicago",
    "entity_state":        "Illinois",
    "entity_zip":          "60601",
    
    # KYC
    "ssn":                 "55-666-7777",
    "ein":                 "55-6667777",
    
    # Investment
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "Illinois",
    
    # Documentation
    "doc_type":            "Articles of Incorporation",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User WITHOUT EIN (Optional Field)
# ============================================================================
ENTITY_USER_NO_EIN = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "Robert",
    "last_name":               "Johnson",
    "entity_name":             "Johnson Holdings",
    "entity_type":             "Corporation",
    "state_of_incorporation":  "Texas",
    
    # Address
    "residential_address": "1000 ENTERPRISE BOULEVARD",
    "city":                "Dallas",
    "state":               "Texas",
    "zip":                 "75201",
    "same_as_residential": True,
    
    # KYC (NO EIN)
    "ssn":                 "33-444-5555",
    "ein":                 None,                    # Optional — skip EIN field
    
    # Investment
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "Texas",
    
    # Documentation
    "doc_type":            "Articles of Incorporation",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User as Corporation (Not Trust)
# ============================================================================
ENTITY_USER_CORPORATION = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "Michael",
    "last_name":               "Brown",
    "entity_name":             "Brown Corporation Inc.",
    "entity_type":             "Corporation",
    "state_of_incorporation":  "Nevada",
    
    # Address
    "residential_address": "5555 CORPORATE DRIVE",
    "city":                "Las Vegas",
    "state":               "Nevada",
    "zip":                 "89101",
    "same_as_residential": True,
    
    # KYC
    "ssn":                 "77-888-9999",
    "ein":                 "77-8889999",
    
    # Investment
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "Nevada",
    
    # Documentation
    "doc_type":            "Articles of Incorporation",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User as LLC
# ============================================================================
ENTITY_USER_LLC = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "Sarah",
    "last_name":               "Wilson",
    "entity_name":             "Wilson Ventures LLC",
    "entity_type":             "Limited Liability Company",
    "state_of_incorporation":  "New York",
    
    # Address
    "residential_address": "789 BROOKLYN STREET",
    "city":                "New York",
    "state":               "New York",
    "zip":                 "10001",
    "same_as_residential": True,
    
    # KYC
    "ssn":                 "22-333-4444",
    "ein":                 "22-3334444",
    
    # Investment
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "New York",
    
    # Documentation
    "doc_type":            "Certificate of Good Standing",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User with High Investment Range
# ============================================================================
ENTITY_USER_HIGH_INVESTMENT = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "David",
    "last_name":               "Martinez",
    "entity_name":             "Martinez Investment Trust",
    "entity_type":             "Revocable Trust",
    "state_of_incorporation":  "Florida",
    
    # Address
    "residential_address": "1111 OCEANFRONT BOULEVARD",
    "city":                "Miami",
    "state":               "Florida",
    "zip":                 "33101",
    "same_as_residential": True,
    
    # KYC
    "ssn":                 "99-111-2222",
    "ein":                 "99-1112222",
    
    # Investment (Higher range)
    "investment_range":    "$10,001 - $50,000",
    "investment_state":    "Florida",
    
    # Documentation
    "doc_type":            "Articles of Incorporation",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User with Irrevocable Trust
# ============================================================================
ENTITY_USER_IRREVOCABLE_TRUST = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "Elizabeth",
    "last_name":               "Anderson",
    "entity_name":             "Anderson Family Irrevocable Trust",
    "entity_type":             "Irrevocable Trust",
    "state_of_incorporation":  "Connecticut",
    
    # Address
    "residential_address": "2222 ESTATE LANE",
    "city":                "Hartford",
    "state":               "Connecticut",
    "zip":                 "06103",
    "same_as_residential": True,
    
    # KYC
    "ssn":                 "44-555-6666",
    "ein":                 "44-5556666",
    
    # Investment
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "Connecticut",
    
    # Documentation
    "doc_type":            "Trust Document",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Entity User with Partnership
# ============================================================================
ENTITY_USER_PARTNERSHIP = {
    **_ENTITY_BASE_FIELDS,
    
    # Entity details
    "first_name":              "James",
    "last_name":               "Taylor",
    "entity_name":             "Taylor & Associates Partnership",
    "entity_type":             "Partnership",
    "state_of_incorporation":  "Colorado",
    
    # Address
    "residential_address": "3333 PARTNERSHIP PLAZA",
    "city":                "Denver",
    "state":               "Colorado",
    "zip":                 "80202",
    "same_as_residential": True,
    
    # KYC
    "ssn":                 "66-777-8888",
    "ein":                 "66-7778888",
    
    # Investment
    "investment_range":    "$2,001 - $10,000",
    "investment_state":    "Colorado",
    
    # Documentation
    "doc_type":            "Partnership Agreement",
    "doc_file_path":       "tests/fixtures/Sample_Test_Document_3.pdf",
}


# ============================================================================
# Test Data Collections (for parameterized tests)
# ============================================================================

ENTITY_USERS_SAME_ADDRESS = [
    ENTITY_BASE_USER,
    ENTITY_USER_CORPORATION,
    ENTITY_USER_LLC,
    ENTITY_USER_HIGH_INVESTMENT,
    ENTITY_USER_IRREVOCABLE_TRUST,
    ENTITY_USER_PARTNERSHIP,
]
"""List of entity users where residential = entity address (for parameterized tests)"""

ENTITY_USERS_DIFFERENT_ADDRESS = [
    ENTITY_USER_DIFFERENT_ADDRESS,
]
"""List of entity users with different residential and entity addresses"""

ENTITY_USERS_NO_EIN = [
    ENTITY_USER_NO_EIN,
]
"""List of entity users without EIN (optional field)"""

ENTITY_USERS_ALL = [
    ENTITY_BASE_USER,
    ENTITY_USER_DIFFERENT_ADDRESS,
    ENTITY_USER_NO_EIN,
    ENTITY_USER_CORPORATION,
    ENTITY_USER_LLC,
    ENTITY_USER_HIGH_INVESTMENT,
    ENTITY_USER_IRREVOCABLE_TRUST,
    ENTITY_USER_PARTNERSHIP,
]
"""All entity test users (for comprehensive coverage)"""

ENTITY_TYPES = [
    "Corporation",
    "Limited Liability Company",
    "Partnership",
    "Trust",
    "Revocable Trust",
    "Irrevocable Trust",
]
"""Valid Entity Types (from RDS-916 requirements)"""

DOCUMENT_TYPES = [
    "Articles of Incorporation",
    "Certificate of Good Standing",
    "Operating Agreement",
    "Partnership Agreement",
    "Trust Document",
    "Bylaws",
]
"""Valid Document Types for Entity documentation upload"""