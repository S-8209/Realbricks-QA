import pytest
from realbricks.mobile.screens.add_bank_screen import AddBankScreen

pytestmark = [pytest.mark.mobile, pytest.mark.regression]


@pytest.mark.mutating
def test_add_bank_flow(new_user_driver):
    """TC01 - new user links a bank through Plaid."""
    bank = AddBankScreen(new_user_driver).open_add_bank().connect_via_plaid()
    assert "Bank added successfully" in bank.toast_text()


def test_already_added_bank(logged_in_driver):
    """TC02 - adding an already-linked bank is rejected."""
    bank = AddBankScreen(logged_in_driver).open_add_bank().connect_via_plaid()
    assert "Bank already exists" in bank.toast_text()
