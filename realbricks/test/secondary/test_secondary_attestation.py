"""RDS-1096 on the web: Secondary Market re-attestation (Unlock modal -> ID upload -> details -> agreement).

Case numbers follow the mobile test-case document so web and mobile results line up.
Read-only tests share one onboarded user who has not attested (created on first run, kept in
test_data/attest_user.json). The mutating test creates its own user because submitting the details cannot be undone.
"""
import json
import logging
import uuid
from pathlib import Path
import pytest
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import BASE_URL
from realbricks.Page.secondary_attestation import DETAILS_TITLE, EMPLOYMENT, OBJECTIVES, SecondaryAttestation
from realbricks.Utils import create_pool_users as pool
from realbricks.conftest import _login
from realbricks.test_data.sign_up_data import _BASE_USER

pytestmark = pytest.mark.ticket("RDS-1096")

logger = logging.getLogger(__name__)
USER_FILE = Path(__file__).parents[2] / "test_data" / "attest_user.json"


def _new_user(browser, prefix: str) -> dict:
    """Register, verify and onboard a John Smith user. Returns its credentials."""
    user = {**_BASE_USER, "email": f"{prefix}{uuid.uuid4().hex[:6]}@yopmail.com"}
    context = browser.new_context()
    try:
        page = context.new_page()
        token = pool.register(page, user, pool.INDIVIDUAL)
        pool.onboard(page, user, pool.INDIVIDUAL, token)
    finally:
        context.close()
    return user


@pytest.fixture(scope="session")
def attest_user(browser) -> dict:
    """Onboarded, not attested, ID already uploaded (so the flow opens on the details screen)."""
    if USER_FILE.exists():
        return {**_BASE_USER, **json.loads(USER_FILE.read_text())}
    user = _new_user(browser, "attest")
    context = browser.new_context()
    try:
        page = _login(context.new_page(), user)
        SecondaryAttestation(page).open_details()   # uploads the ID on the way, in whichever order the app asks
    finally:
        context.close()
    USER_FILE.write_text(json.dumps({"email": user["email"]}) + "\n")
    return user


@pytest.fixture
def flow(page: Page, attest_user) -> SecondaryAttestation:
    _login(page, attest_user)
    return SecondaryAttestation(page)


@pytest.fixture
def details(flow) -> SecondaryAttestation:
    flow.open_details()
    return flow


# ── Section 1: Unlock modal ──

class TestUnlockModal:
    def test_1_1_unlock_modal_appears_on_buy(self, flow):
        flow.open_unlock_modal()
        expect(flow.unlock_title.first).to_be_visible()
        expect(flow.start_button).to_be_visible()

    def test_1_2_start_application_opens_details_not_signing(self, flow):
        flow.open_unlock_modal()
        flow.start_application()
        expect(flow.details_title).to_be_visible()
        assert not flow.page.get_by_text("SECONDARY MARKET TRADING AGREEMENT", exact=True).is_visible()

    def test_1_3_remind_me_later_dismisses(self, flow):
        flow.open_unlock_modal()
        flow.remind_button.click()
        expect(flow.unlock_title.first).not_to_be_visible()
        assert not flow.page.get_by_text(DETAILS_TITLE).is_visible() and not flow.id_title.is_visible()
        assert flow.page.url.rstrip("/") == BASE_URL

    def test_1_3_close_icon_dismisses(self, flow):
        flow.open_unlock_modal()
        flow.modal_close.last.click()
        expect(flow.unlock_title.first).not_to_be_visible()
        assert not flow.page.get_by_text(DETAILS_TITLE).is_visible() and not flow.id_title.is_visible()

    def test_1_4_modal_copy(self, flow):
        """Copy as it stands today. The approved wording is still an open question, so this records it."""
        flow.open_unlock_modal()
        body = flow.page.locator(".ant-modal-body").last.inner_text()
        assert "Unlock Your Trading Access" in body
        assert "Apply today to access Realbricks' Secondary Marketplace" in body


# ── Section 2: Attestation details ──

class TestAttestationDetails:
    def test_2_1_fields_shown_in_order(self, details):
        text = details.details_text()
        positions = [text.index(t) for t in ("Employment status", "Are you associated with a broker-dealer?", "Investment objective")]
        assert positions == sorted(positions), f"unexpected order: {positions}"

    def test_2_2_employment_options(self, details):
        assert details.labels(EMPLOYMENT) == EMPLOYMENT
        assert details.page.get_by_role("radio").count() == len(EMPLOYMENT) + 2 + len(OBJECTIVES)

    def test_2_3_employer_and_occupation_appear_for_employed(self, details):
        expect(details.employer).not_to_be_visible()
        details.page.get_by_text("Employed", exact=True).click()
        expect(details.employer).to_be_visible()
        expect(details.occupation).to_be_visible()
        assert "optional" in details.details_text()

    @pytest.mark.parametrize("status", ["Unemployed", "Student", "Retired"])
    def test_2_4_employer_and_occupation_hidden_for_other_statuses(self, details, status):
        details.page.get_by_text("Employed", exact=True).click()
        expect(details.employer).to_be_visible()
        details.page.get_by_text(status, exact=True).click()
        expect(details.employer).not_to_be_visible()
        expect(details.occupation).not_to_be_visible()

    def test_2_6_broker_dealer_options(self, details):
        box = details.page.locator(".ant-modal-body").last
        assert box.get_by_text("Yes", exact=True).count() == 1 and box.get_by_text("No", exact=True).count() == 1

    def test_2_7_investment_objective_options(self, details):
        assert details.labels(OBJECTIVES) == OBJECTIVES

    def test_2_8_continue_needs_every_required_field_and_sends_nothing(self, details):
        sent = []
        details.page.on("request", lambda r: sent.append(r.url) if r.method != "GET" and "/api/" in r.url else None)
        expect(details.continue_button).to_be_disabled()
        details.page.get_by_text("Student", exact=True).click()
        expect(details.continue_button).to_be_disabled()
        details.page.locator(".ant-modal-body").last.get_by_text("No", exact=True).click()
        expect(details.continue_button).to_be_disabled()
        details.page.get_by_text(OBJECTIVES[0], exact=True).click()
        expect(details.continue_button).to_be_enabled()
        assert sent == [], f"requests sent before submit: {sent}"

    def test_2_11_values_after_closing_and_reopening(self, details):
        details.fill_required(status="Student", broker="Yes", objective=OBJECTIVES[2])
        details.modal_close.last.click()
        expect(details.details_title).not_to_be_visible()
        details.open_details()
        checked = [r.get_attribute("aria-checked") or r.is_checked() for r in details.page.get_by_role("radio").all()]
        assert any(str(c).lower() == "true" for c in checked), "values were discarded with no warning"

    def test_6_3_free_text_fields_stop_at_100_characters(self, details):
        details.page.get_by_text("Employed", exact=True).click()
        for field in (details.employer, details.occupation):
            field.fill("x" * 150)
            assert len(field.input_value()) == 100

    def test_6_4_special_characters_and_emoji_are_kept(self, details):
        details.page.get_by_text("Employed", exact=True).click()
        text = "O'Brien & Sons <b>#1</b> 🏠"
        details.employer.fill(text)
        details.occupation.fill("Dev/Ops – "+"é")
        assert details.employer.input_value() == text
        expect(details.details_title).to_be_visible()


# ── Sections 2.5, 2.9, 3.1, 3.2, 3.4, 6.2: the submit path (cannot be undone, so it has its own user) ──

@pytest.mark.mutating
def test_submit_path_with_a_fresh_user(page: Page, browser):
    """Order for a user with no ID: Unlock modal -> Start Application -> ID upload -> details -> agreement."""
    user = _new_user(browser, "attestm")
    _login(page, user)
    flow = SecondaryAttestation(page)
    puts = []
    page.on("request", lambda r: puts.append(r.url.split("/api/v1")[-1]) if r.method == "PUT" and "/api/" in r.url else None)

    # 3.1: Buy now opens the Unlock modal; Start Application asks for the ID before anything else
    flow.open_unlock_modal()
    flow.start_application()
    expect(flow.id_title).to_be_visible()
    assert not flow.details_title.is_visible(), "details shown before the ID upload"
    assert not flow.agreement_title.is_visible(), "agreement shown before the ID upload"

    # 3.1, 3.2: after the ID upload come the details, not the agreement
    flow.upload_id_if_asked()
    assert not flow.agreement_title.is_visible(), "agreement opened straight after the ID upload; details were skipped (3.2)"
    expect(flow.details_title).to_be_visible()

    # 2.5: Employer and Occupation are optional; 6.2: a double click sends one request
    flow.fill_required(status="Employed")
    flow.continue_button.dblclick()
    expect(flow.agreement_title).to_be_visible(timeout=30000)
    assert puts.count("/user/financial-info") == 1, f"details sent {puts.count('/user/financial-info')} times: {puts}"

    # 3.4: the details screen keeps showing until the details are filled AND the agreement is signed,
    # so closing at the agreement and starting again opens the details (not the ID upload, not the agreement)
    page.locator(".ant-modal-close").last.click()
    flow.open_unlock_modal()
    flow.start_application()
    expect(flow.details_title).to_be_visible()
    assert not flow.id_title.is_visible() and not flow.agreement_title.is_visible()
    flow.fill_required(status="Employed")
    flow.continue_button.click()
    expect(flow.agreement_title).to_be_visible(timeout=30000)
