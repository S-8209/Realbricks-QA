"""Backend calls the mobile sign-up test needs, so it never has to open the inbox.

The login API takes the password encrypted by the front end (CryptoJS AES, random salt), not plain text. The server
decrypts whatever it receives, so one fixed ciphertext of the standard test password works for every test user."""
import requests
from realbricks.Configs.constants import API_BASE_URL

# CryptoJS ciphertext of "Test@123" (copied from the web app's login request)
ENCRYPTED_TEST_PASSWORD = "U2FsdGVkX1/0MFTNEHA8RfsGphmQcDeOmD+yljx6Ufg="


def login_token(email, encrypted_password=ENCRYPTED_TEST_PASSWORD):
    """Access token for a user, also valid before the email is verified."""
    r = requests.post(f"{API_BASE_URL}/api/v1/login", params={"loginType": "Web"},
                      json={"email": email, "password": encrypted_password}, timeout=30)
    token = ((r.json() or {}).get("data") or {}).get("accessToken")
    assert token, f"API login for {email} failed: {r.status_code} {r.text[:200]}"
    return token


def verify_email(email, encrypted_password=ENCRYPTED_TEST_PASSWORD):
    """Same effect as clicking 'Activate my account' in the yopmail message."""
    token = login_token(email, encrypted_password)
    r = requests.get(f"{API_BASE_URL}/api/v1/user/verify-email", params={"token": token},
                     allow_redirects=False, timeout=30)
    assert r.status_code == 302, f"verify-email gave {r.status_code}: {r.text[:200]}"
    return r
