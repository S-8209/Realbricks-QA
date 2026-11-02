from playwright.sync_api import Playwright, sync_playwright
from realbricks.Configs.constants import API_BASE_URL
BASE_URL = "https://staging-backend.realbricks.com"

class APIBase:
    def __init__(self, playwright: Playwright):
        self.request_context = playwright.request.new_context(base_url=API_BASE_URL)
        self.token = None

    def get_token(self, email: str, password: str):
        response = self.request_context.post(
            url="/api/v1/login?loginType=Web",
            data={"email": email, "password": password},
            headers={"Content-Type": "application/json; charset=utf-8"}
        )
        assert response.ok
        response_body = response.json()
        self.token = response_body["data"]["accessToken"]
        return self.token

    def create_order(self, property_id, funding_source_id, no_of_shares, price_per_share):
        order_data = {
            "propertyId": property_id,
            "fundingSourceId": funding_source_id,
            "noOfShares": no_of_shares,
            "pricePerShare": price_per_share
        }
        response = self.request_context.post(
            url="/api/v1/payment/bid",
            data=order_data,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json; charset=utf-8"
            }
        )
        assert response.ok, f"Order failed: {response.status} {response.text()}"
        return response.json()["data"]

def buy_primary_buy_shares()

with sync_playwright() as playwright:
    api = APIBase(playwright)
    api.get_token("sagar1595@yopmail.com", "your_real_password")
    order = api.create_order(property_id="281", funding_source_id="2687", no_of_shares=1, price_per_share=10)
    print(order)