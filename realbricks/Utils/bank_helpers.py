"""Steps shared by the bank tests: the two Plaid sandbox accounts, deleting a bank from the list, reading banks from the API."""
import requests

from realbricks.Configs.constants import API_BASE_URL
from realbricks.Page.bank_page import DELETE_OPTION, PaymentMethodsPage

CHASE, BANK_OF_AMERICA = "0000", "1111"      # Plaid sandbox: Plaid Checking ends 0000, Plaid Saving ends 1111
BANKS = {CHASE: ("Chase", "Plaid Checking"), BANK_OF_AMERICA: ("Bank of America", "Plaid Saving")}


def delete_bank(payments: PaymentMethodsPage, last_four: str) -> bool:
    """Row menu > Delete linked account, then confirm if the app asks. Returns True if a confirmation was shown."""
    payments.choose(last_four, DELETE_OPTION)
    return payments.confirm_if_asked()


def banks_via_api(token: str) -> list:
    response = requests.get(f"{API_BASE_URL}/api/v1/payment/funding-sources",
                            headers={"Authorization": f"Bearer {token}"}, timeout=60)
    assert response.status_code == 200, f"bank list gave {response.status_code}: {response.text[:200]}"
    return response.json()["data"]["banks"]
