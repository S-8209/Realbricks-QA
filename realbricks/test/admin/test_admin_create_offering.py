"""RDS-861: Create Offering in Alto (staging only, Alto sandbox). The tests here that only LOOK at the form change nothing;
tests that save a property are marked 'mutating' because every property and offering they create stays on staging."""
import struct
import time
import zlib
import pytest
from playwright.sync_api import expect
from realbricks.DB.db_connector import DBConnector
from realbricks.Page.admin_property_page import AdminPropertyPage
from realbricks.Utils.secondary_helpers import admin_ui_login

pytestmark = pytest.mark.ticket("RDS-861")


@pytest.fixture(scope="module")
def super_admin_context(browser):
    db = DBConnector()
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    admin_ui_login(ctx, db)   # sagar10@yopmail.com is a Super Admin
    db.close()
    yield ctx
    ctx.close()


@pytest.fixture
def add_property(super_admin_context):
    page = super_admin_context.new_page()
    form = AdminPropertyPage(page)
    form.open_add_property()
    yield form
    page.close()


class TestPermissions:
    def test_co01_super_admin_sees_the_alto_checkbox(self, add_property):
        expect(add_property.alto_section).to_be_visible()
        expect(add_property.alto_label).to_be_visible()
        expect(add_property.alto_checkbox).to_have_count(1)
        expect(add_property.alto_checkbox).to_be_enabled()

    def test_co01_checkbox_is_optional_and_starts_unselected(self, add_property):
        """R-03: not every property is eligible for IRA investment, so it must not be preselected."""
        expect(add_property.alto_checkbox).not_to_be_checked()
        add_property.alto_checkbox.check()
        expect(add_property.alto_checkbox).to_be_checked()
        add_property.alto_checkbox.uncheck()
        expect(add_property.alto_checkbox).not_to_be_checked()


def _png(path, rgb):
    w = h = 64
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def pdfs(tmp_path):
    """Two valid-enough PDFs above the 1KB minimum the form enforces ('File size should be between 1KB to 10MB')."""
    head = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    pad = b"".join(b"%% QA padding line %04d xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\n" % i for i in range(40))
    out = {}
    for kind in ("operating", "purchase"):
        path = tmp_path / f"{kind}.pdf"
        path.write_bytes(head + pad + b"trailer<</Root 1 0 R/Size 4>>\n%%EOF\n")
        out[kind] = str(path)
    return out


@pytest.fixture
def four_images(tmp_path):
    paths = []
    for i, colour in enumerate([(200, 50, 50), (50, 200, 50), (50, 50, 200), (200, 200, 50)], 1):
        p = tmp_path / f"qa{i}.png"
        _png(p, colour)
        paths.append(str(p))
    return paths


@pytest.mark.mutating
class TestCreateWithoutAlto:
    def test_co06_create_property_with_checkbox_unselected(self, add_property, four_images, db_client):
        """Creates ONE real property on staging. No Alto offering must be requested or stored."""
        name = f"QA Alto CO06 {int(time.time())}"
        add_property.fill_minimum(name, four_images)
        expect(add_property.alto_checkbox).not_to_be_checked()
        result = add_property.publish_and_capture()
        print(f"\nRESULT CO-06 {name}: status {result['status']} | createAltoOffering={result['request'].get('createAltoOffering')} "
              f"altoOfferingDocs={result['request'].get('altoOfferingDocs')} | response {str(result['response'])[:400]}")
        assert result["status"] in (200, 201), result
        assert result["request"]["createAltoOffering"] is False
        assert "altoError" not in str(result["response"]), "no Alto call was requested, so there must be no Alto error"
        property_id = result["response"]["data"]["id"]
        assert not db_client.fetch_all('SELECT id FROM public."AltoOffering" WHERE "propertyId"=%s', (property_id,)), "an Alto offering was stored"


@pytest.mark.mutating
class TestCreateWithAlto:
    @pytest.mark.xfail(strict=False, reason="On staging the Alto create call fails for a valid form: the server answers altoError=True and nothing is stored "
                                           "in AltoOffering/AltoOfferingDocument (properties 299, 300). Cause unknown (escrow bank fields? Alto sandbox "
                                           "credentials? required payload fields, BL-08). Remove once Backend fixes it or confirms the cause.")
    def test_co07_create_property_with_checkbox_selected(self, add_property, four_images, pdfs, db_client):
        """Creates ONE real property on staging AND one offering in the Alto sandbox (neither can be deleted)."""
        name = f"QA Alto CO07 {int(time.time())}"
        add_property.fill_minimum(name, four_images)
        add_property.alto_checkbox.check()
        add_property.attach_alto_documents(pdfs["operating"], pdfs["purchase"])
        result = add_property.publish_and_capture()
        data = result["response"].get("data") or {}
        property_id = data.get("id")
        rows = []
        for _ in range(10):   # give an asynchronous Alto call up to ~30s to store its result
            db_client.conn.rollback()
            rows = db_client.fetch_all('SELECT * FROM public."AltoOffering" WHERE "propertyId"=%s', (property_id,)) if property_id else []
            if rows:
                break
            time.sleep(3)
        alto_fields = {k: v for k, v in {**result["response"], **data}.items() if "alto" in k.lower() or k in ("message", "isError")}
        print(f"RESULT CO-07 alto-related response fields: {alto_fields}")
        print(f"\nRESULT CO-07 {name}: status {result['status']} | createAltoOffering={result['request'].get('createAltoOffering')} | "
              f"AltoOffering rows {[{k: str(v) for k, v in dict(r).items() if k not in ('createdBy', 'updatedBy', 'deletedBy')} for r in rows]}")
        assert result["status"] in (200, 201), result
        assert result["request"]["createAltoOffering"] is True
        assert len(rows) == 1, f"expected exactly one stored Alto offering for property {property_id}, found {len(rows)}"
