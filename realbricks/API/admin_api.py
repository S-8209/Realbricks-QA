import logging
from playwright.sync_api import APIRequestContext
from realbricks.Configs.constants import ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_TOKEN

logger = logging.getLogger(__name__)


class AdminAPI:
    """Admin panel API calls (staging-adminpanel)."""

    def __init__(self, request_context: APIRequestContext, db_client=None):
        """db_client: DBConnector used to read the login OTP from AdminOTP (not needed with ADMIN_TOKEN)."""
        self.request = request_context
        self.db = db_client
        self.token = ADMIN_TOKEN

    def login(self) -> str:
        """Get an admin access token. Uses ADMIN_TOKEN as-is when it is set.
        Otherwise: password login, read the OTP it triggers from the DB, then validate it."""
        if self.token:
            logger.info("Using ADMIN_TOKEN from env")
            return self.token
        assert ADMIN_EMAIL and ADMIN_PASSWORD, "Set ADMIN_EMAIL and ADMIN_PASSWORD (or ADMIN_TOKEN) in .env"
        assert self.db, "AdminAPI needs a db_client to read the login OTP (or set ADMIN_TOKEN)"

        started = self.db.now()
        response = self.request.post(
            "/api/v1/login?loginType=Web",
            data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        assert response.ok, f"Admin login failed: {response.status} {response.text()}"
        step_one_token = response.json()["data"]["accessToken"]

        otp = self.db.wait_for_admin_otp(since=started)
        assert otp, "No admin OTP found in AdminOTP after login"
        response = self.request.post(
            "/api/v1/login/validate-otp",
            data={"otp": str(otp)},
            headers={"Authorization": f"Bearer {step_one_token}"},
        )
        assert response.ok, f"Admin OTP validation failed: {response.status} {response.text()}"
        self.token = (response.json().get("data") or {}).get("accessToken") or step_one_token
        logger.info(f"Admin logged in with OTP: {ADMIN_EMAIL}")
        return self.token

    def approve_secondary_trades(self, matched_trade_ids: list) -> dict:
        """Approve matched secondary trades (MatchedTradeApproval.id values)."""
        response = self.request.post(
            "/api/v1/transactions/secondary-trade/bulk-approve",
            data={"selectedTradeId": [str(i) for i in matched_trade_ids]},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        assert response.ok, f"Trade approval failed: {response.status} {response.text()}"
        logger.info(f"Approved matched trades: {matched_trade_ids}")
        return response.json()

    # ── Users and transfers ──

    @staticmethod
    def _rows(data):
        """The list inside a paged response's 'data' (the key name differs per endpoint)."""
        if isinstance(data, list):
            return data
        return next((v for v in (data or {}).values() if isinstance(v, list)), [])

    def find_user(self, email: str) -> dict | None:
        response = self.request.get(
            "/api/v1/users", params={"search": email, "page": 1, "limit": 20}, headers=self._auth()
        )
        assert response.ok, f"User search failed: {response.status} {response.text()}"
        rows = self._rows(response.json()["data"])
        return next((r for r in rows if str(r.get("email", "")).lower() == email.lower()), None)

    def manual_kyc(self, user_id: int) -> None:
        """Run the KYC/AML check by hand for a user whose automatic check did not pass."""
        response = self.request.put(f"/api/v1/users/manual-kyc-aml/{user_id}", headers=self._auth())
        assert response.ok, f"Manual KYC failed for user {user_id}: {response.status} {response.text()}"
        logger.info(f"Manual KYC/AML done for user {user_id}")

    def kyb_approve(self, user_id: int) -> None:
        """Manually approve KYB (business verification) for an entity user."""
        response = self.request.put(f"/api/v1/users/entity/kyb-approve/{user_id}", headers=self._auth())
        assert response.ok, f"KYB approval failed for user {user_id}: {response.status} {response.text()}"
        logger.info(f"KYB approved for user {user_id}")

    def pending_transfers(self, search: str) -> list:
        response = self.request.get(
            "/api/v1/transactions/withdawal",
            params={"search": search, "isWithdrawalApproved": "Pending", "page": 1, "limit": 50},
            headers=self._auth(),
        )
        assert response.ok, f"Transfer list failed: {response.status} {response.text()}"
        return self._rows(response.json()["data"])

    def approve_transfer(self, transfer_id) -> None:
        response = self.request.put(f"/api/v1/users/approve-transfer/{transfer_id}", headers=self._auth())
        assert response.ok, f"Transfer approval failed for {transfer_id}: {response.status} {response.text()}"
        logger.info(f"Approved transfer {transfer_id}")

    # ── Properties ──

    def _auth(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    def get_property(self, property_id: int) -> dict:
        response = self.request.get(f"/api/v1/properties/{property_id}", headers=self._auth())
        assert response.ok, f"Get property {property_id} failed: {response.status} {response.text()}"
        return response.json()["data"]

    def find_property(self, name: str) -> dict | None:
        """First property whose name matches exactly (case-insensitive), or None."""
        response = self.request.get(
            "/api/v1/properties", params={"search": name, "perPage": 50}, headers=self._auth()
        )
        assert response.ok, f"Property search failed: {response.status} {response.text()}"
        for prop in response.json()["data"]["properties"]:
            if prop["name"].strip().lower() == name.strip().lower():
                return prop
        return None

    def create_property(self, payload: dict) -> dict:
        """POST /api/v1/properties. Returns the response 'data' (may include the new property id)."""
        response = self.request.post("/api/v1/properties", data=payload, headers=self._auth())
        assert response.ok, f"Property creation failed: {response.status} {response.text()}"
        logger.info(f"Created property: {payload['name']}")
        return response.json().get("data") or {}
