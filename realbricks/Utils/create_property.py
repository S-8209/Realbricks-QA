"""Create a fresh Initial Offering property on staging by cloning an existing one through the admin API.

    python -m realbricks.Utils.create_property --name "SM Pool Property 1" --shares 1400

Cloning avoids hand-building ~50 required fields (images, type, city, state, amenities, finance).
"""
import argparse
import logging
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from realbricks.API.admin_api import AdminAPI
from realbricks.Configs.constants import ADMIN_API_BASE_URL
from realbricks.DB.db_connector import DBConnector

logger = logging.getLogger(__name__)

TEMPLATE_PROPERTY_ID = 293      # "October": a plain Initial Offering, $10 a share
DEFAULT_TOTAL_SHARES = 1400     # 10 users x 140 shares
IMAGE_KEYS = [f"image{i}" for i in range(1, 10)] + ["primaryImage"]
CLONED_FIELDS = (
    "address", "bed", "bath", "sqFt", "yearBuild", "propertyDesc", "minimumPrice",
    "rentPerNight", "rentPerMonth", "managementPartnerDesc", "brokerName", "brokerDetail",
    "marketName", "managementPartnerName", "marketDesc", "latitude", "longitude",
    "streetAddress", "zipCode", "tag", "duration", "isRegD",
)
READ_ONLY_FINANCE_FIELDS = ("leverage", "totalCost")


def _stored_path(signed_url: str) -> str:
    """'https://<bucket>.s3.../<key>?X-Amz-...'  ->  '<bucket>/<key>' (how the API stores image paths)."""
    parsed = urlparse(signed_url)
    return f"{parsed.hostname.split('.')[0]}{parsed.path}"


def build_payload(template: dict, name: str, total_shares: int, per_share_price: float = None) -> dict:
    """Map a GET /properties/{id} response onto the POST /properties request."""
    finance, status = dict(template["finance"]), template["status"]
    for field in READ_ONLY_FINANCE_FIELDS:
        finance.pop(field, None)
    price = per_share_price or finance["perSharePrice"]

    payload = {key: template[key] for key in CLONED_FIELDS if template.get(key) is not None}
    payload.update(finance)
    payload.update(status)
    payload.update(
        name=name,
        totalShare=total_shares,
        perSharePrice=price,
        equityRaised=total_shares * price,
        purchasePrice=total_shares * price,
        typeId=template["propertyType"]["id"],
        cityId=template["city"]["id"],
        stateId=template["state"]["id"],
        amenitiesId=[a["id"] for a in template["amenities"]],
        documents=[],
    )
    # the API rejects a dividend date in the past, and a cloned template's date ages out
    if datetime.strptime(payload["dividendDate"], "%m/%d/%Y").date() < date.today():
        payload["dividendDate"] = (date.today() + timedelta(days=90)).strftime("%m/%d/%Y")
    for key, url in template["images"].items():
        if key in IMAGE_KEYS and url:
            # primaryImage holds a field name ("image1"), not a URL
            payload[key] = _stored_path(url) if url.startswith("http") else url
    return payload


def create_property(admin: AdminAPI, name: str, total_shares: int = DEFAULT_TOTAL_SHARES,
                    template_id: int = TEMPLATE_PROPERTY_ID, per_share_price: float = None) -> dict:
    """Create the property unless one with this name already exists. Returns its list entry."""
    existing = admin.find_property(name)
    if existing:
        logger.info(f"Property '{name}' already exists (id={existing['id']}), not creating another")
        return existing
    payload = build_payload(admin.get_property(template_id), name, total_shares, per_share_price)
    admin.create_property(payload)
    created = admin.find_property(name)
    assert created, f"Property '{name}' was created but is not in the property list"
    logger.info(f"Property ready: id={created['id']}, name={created['name']}, shares={created['totalShare']}")
    return created


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--shares", type=int, default=DEFAULT_TOTAL_SHARES)
    parser.add_argument("--price", type=float, default=None, help="per-share price (default: the template's)")
    parser.add_argument("--template", type=int, default=TEMPLATE_PROPERTY_ID, help="property id to clone")
    args = parser.parse_args()

    db = DBConnector()
    try:
        with sync_playwright() as p:
            ctx = p.request.new_context(base_url=ADMIN_API_BASE_URL)
            admin = AdminAPI(ctx, db)
            admin.login()
            prop = create_property(admin, args.name, args.shares, args.template, args.price)
            print(f"id={prop['id']} name={prop['name']} totalShare={prop['totalShare']}")
    finally:
        db.close()
