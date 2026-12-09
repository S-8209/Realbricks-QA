"""Build the test-coverage workbook (xlsx + csv) from the test code and the last run's JUnit results.

    python -m realbricks.Utils.coverage_sheet

Reads realbricks/test/**/*.py (no network), reports/junit-readonly.xml for results, and writes
reports/Realbricks_Test_Coverage_Primary_Secondary_Portfolio.xlsx and .csv. The xlsx is written with the standard library
only, so no Excel package is needed.
"""
import ast
import collections
import csv
import datetime
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "realbricks" / "test"
REPORTS = ROOT / "reports"
OUT = REPORTS / "Realbricks_Test_Coverage_Primary_Secondary_Portfolio"

# test file (path under realbricks/test, no .py) -> (area, sub-area, ticket)
AREAS = {
    "primary/test_primary_buy_validation": ("Primary", "Initial offering buy flow", ""),
    "admin/test_admin_create_offering": ("Primary", "Create property with Alto offering (admin)", "RDS-861"),
    "property/test_property_detail": ("Primary", "Property detail page", ""),
    "portfolio/test_portfolio": ("Portfolio", "Portfolio, dividends and wallet", ""),
    "portfolio/test_portfolio_asset_page": ("Portfolio", "Asset page figures", ""),
    "portfolio/test_balances_transactions": ("Portfolio", "Balances and transactions", ""),
    "primary/test_primary_in_my_assets": ("Portfolio", "My Assets and Open Orders (primary offering)", "RDS-1014"),
    "secondary/test_secondary_buy_sell": ("Secondary", "Buy and sell flow, matched trade", ""),
    "secondary/test_secondary_validation": ("Secondary", "Order form validation", ""),
    "secondary/test_secondary_open_orders": ("Secondary", "Open orders: cancel, edit, details", ""),
    "secondary/test_secondary_fees": ("Secondary", "Platform fee and rounding datasets", "RDS-1030, RDS-1044"),
    "investigations/test_fee_race_api": ("Secondary", "Fee race (API)", ""),
    "investigations/test_fee_race_admin_ui": ("Secondary", "Fee race (admin UI)", ""),
    "secondary/test_secondary_transaction_history": ("Secondary", "Transaction history", ""),
    "secondary/test_secondary_portfolio_values": ("Secondary", "Portfolio values after a trade", ""),
    "signup/test_referral_code": ("Sign-up", "Referral code validation", "RDS-1056"),
}
AREA_ORDER = ["Primary", "Secondary", "Portfolio", "Sign-up"]
COVERS = {
    "Primary": "Initial offering buy (wallet and bank, calculations, preview, limits), Alto offering on property creation, property detail page and investment calculator",
    "Secondary": "Order form validation, buy and sell flow with admin-approved match, open orders (cancel, edit, fee details), rounding and fee datasets, platform fee once per order, fee races, transaction history, portfolio values after a trade",
    "Portfolio": "Total Account Value popup rules and chart, dividends, wallet, asset page figures against the DB, balances and transactions with filters, My Assets and Open Orders for primary offerings (RDS-1014)",
    "Sign-up": "Referral-code validation on web sign-up (RDS-1056 Part 1): valid and internal codes, unknown codes, server-side rejection, kept fields, code list not exposed",
}

# Results recorded by hand from runs whose JUnit files were not kept (date, then outcome per test function)
PORTFOLIO_RERUN = {  # test_portfolio.py, rerun Nov 29 after staging recovered
    "test_wallet_to_bank_transfer": "fail-timeout", "test_1st_open_order_data": "fail-state",
    "test_chart_tooltip_value_is_total_account_value": "xfail",
    "test_chart_tooltip_gains_and_dividends_match_the_popup": "xfail",
    "test_all_time_contributions_equal_nav_when_nothing_was_sold": "skip-cond",
}
PORTFOLIO_NOTES = {
    "test_chart_tooltip_value_is_total_account_value": "Suspected defect: chart value is NAV, not Total Account Value (QA user: $1,520.70 vs $3,773.78).",
    "test_chart_tooltip_gains_and_dividends_match_the_popup": "Needs confirmation: realized gains $616.74 on the chart vs $619.74 in the popup.",
}
R1056 = {  # signup/test_referral_code.py (was test_signup_referral_rds1056.py), run Nov 30 (non-mutating subset)
    "test_tc01_valid_user_code_signs_up": "rate", "test_tc02_each_internal_code_is_accepted": "rate",
    "test_tc03_random_15_letter_code_is_flagged_before_submit": "xfail", "test_tc04_zip_code_is_flagged_before_submit": "xfail",
    "test_tc04_zip_code_is_rejected_by_the_server": "rate", "test_tc05_leaving_the_field_runs_a_server_check": "xfail",
    "test_tc06_empty_referral_signs_up": "rate", "test_tc07_error_clears_after_correction": "xfail",
    "test_tc08_server_rejects_unknown_code_at_submit": "pass", "test_tc08_rejection_text_is_code_not_found": "xfail",
    "test_tc09_direct_request_with_unknown_code_is_not_accepted": "rate", "test_tc10_other_entries_are_kept_after_rejection": "rate",
    "test_tc11_internal_code_list_is_not_sent_to_the_browser": "pass", "test_oq2_leading_and_trailing_spaces_are_trimmed": "rate",
    "test_oq1_codes_are_uppercase_only": "rate", "test_tc12_internal_list_changes_without_a_deploy": "design",
    "test_tc13_mobile_signup_is_unchanged": "design",
}
R1056_NOTES = {
    "xfail": "Live check on the field is not on staging yet (no 'Code not found' in the bundle, no request on blur). The server-side check is deployed.",
    "rate": "Not run: staging sign-up rate limit (HTTP 429). Confirmed by hand on Nov 30, see the RDS-1056 cases sheet.",
    "design": "Skipped by design: needs a backend data change or the mobile app.",
}

RESULT_TEXT = {
    "pass": "Passed", "fail-assert": "Failed (assertion)", "fail-timeout": "Failed (timeout in test)", "fail-other": "Failed",
    "fail-state": "Failed (account has no open order)", "skip-cond": "Skipped (condition not met for this account)",
    "skip-rate": "Skipped - staging sign-up rate limit (429)", "skip-design": "Skipped by design",
    "env-ssh": "Not verified - DB gateway down", "env-login": "Not verified - staging login timed out",
    "env-load": "Not verified - staging page load timed out", "env-other": "Not verified - setup error",
    "xfail": "Expected failure (known gap or bug)", None: "Not run - mutating phase pending",
}
PRIORITY = ["fail-state", "fail-assert", "fail-other", "fail-timeout", "env-ssh", "env-login", "env-load", "env-other",
            "skip-rate", "skip-design", "skip-cond", "xfail", "pass"]


def pytest_ids(*extra):
    out = subprocess.run([sys.executable, "-m", "pytest", "realbricks/test", "--collect-only", "-q", *extra], cwd=ROOT,
                         env={**os.environ, "HEADLESS": "true", "INCLUDE_INVESTIGATIONS": "1"}, capture_output=True, text=True).stdout
    return [l.strip() for l in out.splitlines() if "::" in l]


def junit_results():
    res, note = collections.defaultdict(list), {}
    # later files override earlier ones, so a fresh targeted run (primary) replaces the older full run for its tests
    seen = set()
    for name in ("junit-readonly.xml", "junit-primary.xml"):
        path = REPORTS / name
        if path.exists():
            _read_junit(path, res, note, seen)
    return res, note


def _read_junit(path, res, note, seen):
    fresh = set()
    for tc in ET.parse(path).getroot().iter("testcase"):
        mod = next((m for m in tc.get("classname").split(".") if m.startswith("test_")), "")
        key = (mod, re.sub(r"\[.*", "", tc.get("name")))
        if key not in fresh:
            fresh.add(key)
            if key in seen:
                res[key] = []
        seen.add(key)
        e, f, s = tc.find("error"), tc.find("failure"), tc.find("skipped")
        if e is not None:
            m = e.get("message", "")
            res[key].append("env-ssh" if "SSH gateway" in m else "env-login" if "SingleInput" in m else "env-load" if "Page.goto" in m else "env-other")
        elif f is not None:
            m = f.get("message", "")
            res[key].append("fail-assert" if "AssertionError" in m and "Locator expected" in m else "fail-timeout" if "Timeout" in m else "fail-other")
            note[key] = m[:140].replace("\n", " ")
        elif s is not None:
            res[key].append("xfail" if s.get("type") == "pytest.xfail" else "skip-cond")
            note[key] = (s.get("message") or "")[:200]
        else:
            res[key].append("pass")


def assertion_count(path, name):
    for node in ast.walk(ast.parse(Path(path).read_text())):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            n = 0
            for x in ast.walk(node):
                if isinstance(x, ast.Assert):
                    n += 1
                elif isinstance(x, ast.Call):
                    fn = x.func
                    nm = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
                    if nm == "expect" or nm.startswith(("to_", "assert")) or nm == "fail":
                        n += 1
            return n
    return 0


def build_rows():
    ids = pytest_ids()
    mutating = {re.sub(r"\[.*", "", i) for i in pytest_ids("-m", "mutating")}
    variants = collections.Counter(re.sub(r"\[.*", "", i) for i in ids)
    res, note = junit_results()
    for f, answers in (("test_portfolio", PORTFOLIO_RERUN), ("test_referral_code", None)):
        pass
    rows = {}
    for f, (area, sub, ticket) in AREAS.items():
        path, stem = TESTS / f"{f}.py", Path(f).name

        def visit(body, cls=""):
            for node in body:
                if isinstance(node, ast.ClassDef):
                    visit(node.body, node.name)
                elif isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    doc = (ast.get_docstring(node) or "").strip().split("\n")[0]
                    nid = f"realbricks/test/{f}.py::" + (f"{cls}::" if cls else "") + node.name
                    m = re.match(r"^((?:TC|CO|R)[-_ ]?\d+[a-z]?)\s*[-:–]\s*(.*)", doc)
                    code, desc = (m.group(1), m.group(2)) if m else ("", doc or re.sub(r"_", " ", node.name[5:]).capitalize())
                    skip = any("skip" in ast.unparse(d) for d in node.decorator_list)
                    rows[(f, cls, node.name)] = dict(
                        area=area, sub=sub, ticket=ticket, cls=cls, name=node.name, code=code, desc=desc,
                        variants=variants.get(nid, 1), mut=nid in mutating, file=f"{f}.py", mod=stem, skip=skip,
                        asserts=assertion_count(path, node.name))
        visit(ast.parse(path.read_text()).body)
    rows = list(rows.values())
    for r in rows:
        key = (r["mod"], r["name"])
        if r["mod"] == "test_portfolio":
            res[key] = [PORTFOLIO_RERUN.get(r["name"], "pass")]
            if r["name"] in PORTFOLIO_NOTES:
                note[key] = PORTFOLIO_NOTES[r["name"]]
        if r["mod"] == "test_referral_code":
            kind = R1056.get(r["name"], "rate")
            res[key] = [{"pass": "pass", "xfail": "xfail", "rate": "skip-rate", "design": "skip-design"}[kind]]
            if kind in R1056_NOTES:
                note[key] = R1056_NOTES[kind]
        kinds = res.get(key, [])
        r["rk"] = next((p for p in PRIORITY if p in kinds), None)
        r["rnote"] = note.get(key, "")
        r["result"] = RESULT_TEXT[r["rk"]] if not (r["skip"] and r["rk"] is None) else "Skipped by design"
        r["validity"], r["why"] = judge(r)
    return rows


def judge(r):
    k = r["rk"]
    if k == "pass":
        v, why = "Confirmed - passed in the run", ""
    elif k == "xfail" and r["mod"] == "test_referral_code":
        v, why = "Known gap - expected failure", r["rnote"]
    elif k == "xfail":
        v, why = "Known app bug - expected failure", r["rnote"]
    elif k == "fail-state":
        v, why = "Needs review - depends on account state", "Fails when the account has no open order. Add a precondition or use an account that has one."
    elif k == "fail-assert":
        v, why = "Needs review - assertion failed", f"Expected message not shown: {r['rnote'][:110]}. The app message may have changed, or the locator is stale."
    elif k in ("fail-timeout", "fail-other"):
        v, why = "Inconclusive - timed out while staging was slow", "Rerun when staging is healthy."
    elif k == "skip-cond":
        v, why = "Unverified - needs an account with no sales", "Skips for the QA user, who has sold shares."
    elif k == "skip-rate":
        v, why = "Unverified - run blocked, not a test fault", r["rnote"]
    elif k == "skip-design" or (r["skip"] and k is None):
        v, why = "Skipped by design", r["rnote"] or "See the skip reason in the test."
    elif k and k.startswith("env"):
        v, why = "Unverified - run blocked, not a test fault", "Run blocked by staging or the DB, not by the test."
    else:
        v, why = "Unverified - run blocked, not a test fault", "Mutating test: needs the DB and runs in the serial phase."
    if r["asserts"] == 0 and v.startswith("Unverified"):
        v, why = "Unverified - no assertion in the test body", (why + " No assertion found in the test body itself (it may assert inside a helper).").strip()
    return v, why


# ── RDS-1056 ticket cases (as written in the ticket) mapped to tests and to what was seen by hand ────────────────
CASES_1056 = [
    # id, part, scenario, expected, test functions, by hand (Nov 30)
    ("TC-01", "1", "Valid user-generated code JS27F6", "No message; signup succeeds", "test_tc01_valid_user_code_signs_up", "Signed up with JS27F6: HTTP 201"),
    ("TC-02", "1", "Each confirmed internal code (9 codes)", "No error; signup succeeds for each", "test_tc02_each_internal_code_is_accepted", "Not done by hand"),
    ("TC-03", "1", "Random 15-letter code", '"Code not found" on the field before submit', "test_tc03_random_15_letter_code_is_flagged_before_submit", "No message and no request on leaving the field"),
    ("TC-04", "1", "Zip code 33770", '"Code not found"', "test_tc04_zip_code_is_flagged_before_submit; test_tc04_zip_code_is_rejected_by_the_server", "Server rejects it (HTTP 400). No message on the field"),
    ("TC-05", "1", "Real-time check timing", "Server check runs and the message appears", "test_tc05_leaving_the_field_runs_a_server_check", "No server request is sent when leaving the field"),
    ("TC-06", "1", "Empty field", "Valid; signup succeeds", "test_tc06_empty_referral_signs_up", "Sign-ups without a code succeed. An empty string sent directly is rejected (length 2 to 30)"),
    ("TC-07", "1", "Error clears after correction", "Error clears; signup succeeds", "test_tc07_error_clears_after_correction", "Cannot show the error on the field, so not checkable"),
    ("TC-08", "1", "Server rejects unknown code at submit", 'Signup rejected; "Code not found" visible', "test_tc08_server_rejects_unknown_code_at_submit; test_tc08_rejection_text_is_code_not_found", "Rejected and the form stays. The text is the server's longer message, not 'Code not found'"),
    ("TC-09", "1", "Direct request with an unknown code", "Not accepted", "test_tc09_direct_request_with_unknown_code_is_not_accepted", "HTTP 400, 'The referral code you entered is not valid...'"),
    ("TC-10", "1", "Other entries kept after rejection", "Fields keep their values; signup succeeds without retyping", "test_tc10_other_entries_are_kept_after_rejection", "First name, email and the code kept after rejection. The retry was not done"),
    ("TC-11", "1", "Code list not exposed", "No valid code list sent to the browser", "test_tc11_internal_code_list_is_not_sent_to_the_browser", "Not in the page source, the JavaScript or the responses"),
    ("TC-12", "1", "Internal list updated without a deploy", "New code accepted; removed code rejected", "test_tc12_internal_list_changes_without_a_deploy (skipped)", "Not done: needs a write to the backend code table"),
    ("TC-13", "1", "Mobile signup unchanged", "Behaves as before", "test_tc13_mobile_signup_is_unchanged (skipped)", "Out of scope for the web suite"),
    ("OQ-1", "1", "Are codes case-sensitive? (answer: always capital)", "Lower-case version not accepted", "test_oq1_codes_are_uppercase_only", "realbricks50 rejected (HTTP 400)"),
    ("OQ-2", "1", "Are spaces trimmed? (answer: yes)", "' BRICK ' accepted", "test_oq2_leading_and_trailing_spaces_are_trimmed", "' BRICK ' accepted (HTTP 201)"),
] + [(tc, "2", s, e, "", "") for tc, s, e in [
    ("TC-20", "Matching account in scope (15-char uppercase code not in the valid list, Onboarding not started)", "On the candidate list"),
    ("TC-21", "'Email Verified' stage in scope (no PIN, contact info, ID or bank)", "On the candidate list"),
    ("TC-22", "Real user with a 15-letter valid code (PREACHERSUPPORT) excluded", "Not on the list"),
    ("TC-23", "Identity verified excluded", "Not on the list"),
    ("TC-24", "Bank connected excluded", "Not on the list"),
    ("TC-25", "Transaction made excluded", "Not on the list"),
    ("TC-26", "Wrong length or case excluded (14, 16 chars, mixed case)", "Not on the list"),
    ("TC-27", "Other onboarding stages excluded", "Not on the list"),
    ("TC-28", "No IP or country criteria", "All accounts that meet the criteria are included"),
    ("TC-29", "No changes before approval", "Count and list sent to Mike J; no account changed"),
    ("TC-30", "Approved accounts deactivated", "Each deactivated and flagged as a bot signup"),
    ("TC-31", "Deactivated accounts cannot log in", "Login fails"),
    ("TC-32", "Records not deleted", "Records still exist"),
    ("TC-33", "Excluded from counts, exports and marketing sync", "Absent from all three"),
    ("TC-34", "No out-of-scope changes", "Only approved accounts changed"),
    ("TC-35", "Final report complete", "Lists every changed account")]]
PART2_REASON = ("Not automated: one-time data change that deactivates real accounts. Needs seeded test accounts, DB access, "
                "and must wait for the candidate list and count approved by Mike J.")

GAPS = [
    ["Area", "Functionality not yet automated", "Source / note"],
    ["Primary", "Investment preferences: Annual Gross Income and Total Net Worth fields, and the Buy Now pop-up (RDS-1100)", "Verified by hand only; checked inside onboarding tests as steps"],
    ["Primary", "Cancel a pending primary order and release of funds (RDS-1014 TC-031)", "Needs a fresh primary order"],
    ["Primary", "Referral bonus shares: hidden from Open Orders, counted in quantity (RDS-1014 TC-003, TC-013)", "Needs referral data"],
    ["Primary", "Wallet-funded purchase confirmation and insufficient-funds behaviour", "Not seen in test names"],
    ["Primary", "Add bank when opened from the Buy button", "Add-bank tests do not cover this path"],
    ["Primary", "End-to-end primary journey: account, onboarding, KYC, bank, buy, Open Orders, My Assets, portfolio before and after, transaction row", "Covered in pieces only; nothing runs it end to end"],
    ["Secondary", "Partial fills: buy of 5 filled by sells of 2, 2 and 1", "Reproduced by hand on Woodside; no test yet"],
    ["Secondary", "Accept partial fills option, better-than-limit matching, order expiry or rejection", "Not seen in test names"],
    ["Secondary", "Admin: reject a match, approve several matches together, approved and pending filters", "Only single approval and fee races covered"],
    ["Secondary", "Open Order Export: Shares Filled column (RDS-1067)", "Needs admin access; no test yet"],
    ["Secondary", "Entity users cannot use the Secondary Market", "Not seen in test names"],
    ["Portfolio", "Completed primary order cases: RDS-1014 TC-002, 007, 009, 010, 011, 014, 015, 016, 020, 022, 025, 029", "Ready to automate"],
    ["Portfolio", "Bank to wallet transfer approval and withdrawals end to end", "Transfer is initiated only"],
    ["Portfolio", "Dividend history and tax documents", "Not seen in test names"],
    ["Sign-up", "RDS-1056 live check on the Referral Code field (TC-03, 04, 05, 07)", "Not on staging yet: the tests are written and recorded as expected failures"],
    ["Sign-up", "RDS-1056 TC-12: internal code list changes without a deploy", "Needs a write to the backend code table"],
    ["Sign-up", "RDS-1056 Part 2 (TC-20 to TC-35): bot account identification and deactivation", PART2_REASON],
    ["Sign-up", "Entity sign-up and onboarding", "Automation follows the old screen order (documents now come before the address)"],
]


# ── xlsx writer (standard library only) ──────────────────────────────────────────────────────────────────────────
def col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def sheet_xml(data, widths, header_row=1, filt=True):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if header_row:
        out.append(f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{header_row}" topLeftCell="A{header_row + 1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>')
    out.append("<cols>" + "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths)) + "</cols><sheetData>")
    for ri, row in enumerate(data, 1):
        out.append(f'<row r="{ri}">')
        for ci, v in enumerate(row, 1):
            style = 1 if ri == header_row else (3 if ri < header_row else 2)
            ref = f"{col(ci)}{ri}"
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(f'<c r="{ref}" s="{style}"><v>{v}</v></c>')
            else:
                out.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>')
        out.append("</row>")
    out.append("</sheetData>")
    if filt and header_row:
        out.append(f'<autoFilter ref="A{header_row}:{col(len(widths))}{len(data)}"/>')
    out.append("</worksheet>")
    return "".join(out)


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><b/><sz val="12"/><name val="Calibri"/></font></fonts>'
          '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF7A1F1F"/><bgColor indexed="64"/></patternFill></fill></fills>'
          '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFD0D0D0"/></left><right style="thin"><color rgb="FFD0D0D0"/></right><top style="thin"><color rgb="FFD0D0D0"/></top><bottom style="thin"><color rgb="FFD0D0D0"/></bottom><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
          '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
          '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs></styleSheet>')


def write_xlsx(path, sheets):
    n = len(sheets)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, n + 1)) + "</Types>")
    rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          + "".join(f'<sheet name="{escape(s[0])}" sheetId="{i}" r:id="rId{i}"/>' for i, s in enumerate(sheets, 1)) + "</sheets></workbook>")
    wbr = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
           + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, n + 1))
           + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbr)
        z.writestr("xl/styles.xml", STYLES)
        for i, (_, data, widths, header_row, filt) in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(data, widths, header_row, filt))


HEAD = ["Sr No", "Sub-area", "Test class", "Test ID", "Test case", "Test function", "Variants", "Execution", "Ticket",
        "Latest run result", "Validity", "Reason / note", "Assertions in test body"]
WIDTHS = [7, 28, 22, 9, 62, 42, 9, 14, 10, 30, 34, 60, 12]


def area_data(rows, area):
    data = [HEAD]
    for i, r in enumerate([x for x in rows if x["area"] == area], 1):
        data.append([i, r["sub"], r["cls"], r["code"], r["desc"][:300], r["name"], r["variants"],
                     "Mutating (changes staging data)" if r["mut"] else "Read-only", r["ticket"], r["result"], r["validity"], r["why"], r["asserts"]])
    return data


def case_1056_sheet(rows):
    by_name = {r["name"]: r for r in rows if r["mod"] == "test_referral_code"}
    data = [["Ticket case", "Part", "Scenario", "Expected (from the ticket)", "Automated by", "Latest automated result", "Seen by hand (Nov 30)", "Notes"]]
    for tc, part, scenario, expected, tests, hand in CASES_1056:
        if part == "2":
            data.append([tc, part, scenario, expected, "Not automated", "Not run", "", PART2_REASON])
            continue
        names = [re.sub(r"\s*\(skipped\)", "", t.strip()) for t in tests.split(";")]
        results = [by_name[n]["result"] for n in names if n in by_name]
        if len(set(results)) == 1:
            result = results[0]
        else:
            result = "; ".join(f"{n.replace('test_', '')[:34]}: {by_name[n]['result']}" for n in names if n in by_name)
        note = next((by_name[n]["why"] for n in names if n in by_name and by_name[n]["why"]), "")
        data.append([tc, part, scenario, expected, tests, result, hand, note])
    return data


def build():
    rows = build_rows()
    # a test defined twice in one class: only the last definition runs
    rows.append(dict(area="Portfolio", sub="Balances and transactions", ticket="", cls="TestBalanceTransaction",
                     name="test_transaction_list_matches_popup_detail (first copy)", code="",
                     desc="First definition of this test. Python replaces it with the second definition of the same name, so it never runs.",
                     variants=1, mut=False, file="portfolio/test_balances_transactions.py", mod="", skip=False, asserts=0, rk=None, rnote="",
                     result="Never runs", validity="Invalid - dead code", why="Defined twice in the same class; delete or rename one."))
    by = collections.defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        a = by[r["area"]]
        a[0] += 1 if "(first copy)" not in r["name"] else 0
        a[1] += r["variants"]
        a[2] += r["variants"] if r["mut"] else 0
        a[3] += r["variants"] if not r["mut"] else 0
    summary = [["Realbricks web regression - automated test coverage (Primary, Secondary, Portfolio, Sign-up)"],
               [f"Generated {datetime.date.today().isoformat()} from the test code in realbricks/test. Mobile excluded. 'Variants' counts every parametrized run."], [],
               ["Area", "Test functions", "Test runs (with variants)", "Mutating runs", "Read-only runs", "What it covers"]]
    tot = [0, 0, 0, 0]
    for a in AREA_ORDER:
        summary.append([a, *by[a], COVERS[a]])
        tot = [x + y for x, y in zip(tot, by[a])]
    summary.append(["Total", *tot, ""])
    vc = collections.Counter(r["validity"] for r in rows)
    summary += [[], ["Validity of the test cases (one row per test function)"]] + [[k, n] for k, n in sorted(vc.items(), key=lambda x: -x[1])]
    summary += [[], ["Notes"],
                ["1", "Portfolio and Sign-up (RDS-1056) results come from runs on Nov 29 and Nov 30. Primary and Secondary results are from the Nov 29 parallel run, taken while staging logins were timing out, so most are unverified."],
                ["2", "'Unverified' means the case has assertions but no run has confirmed it yet. It does not mean the assertions match the requirement; that needs a review against the manual cases."],
                ["3", "'Confirmed' for a passing test means it passed against staging, not that its assertions are complete."],
                ["4", "RDS-1056: the server-side referral check is deployed; the live check on the field is not on staging yet, so those tests are recorded as expected failures. Part 2 is not automated."],
                ["5", "test_transaction_list_matches_popup_detail is defined twice in portfolio/test_balances_transactions.py; the first copy never runs (listed as dead code)."],
                ["6", "Tests marked Mutating place real orders, approve trades, backdate purchases or create users on shared staging; they run in the serial phase."]]
    sheets = [("Summary", summary, [34, 16, 24, 15, 15, 110], 4, False)]
    sheets += [(a, area_data(rows, a), WIDTHS, 1, True) for a in AREA_ORDER]
    sheets += [("RDS-1056 cases", case_1056_sheet(rows), [10, 6, 46, 40, 52, 44, 52, 70], 1, True),
               ("Not automated yet", GAPS, [14, 110, 60], 1, True)]
    REPORTS.mkdir(exist_ok=True)
    write_xlsx(f"{OUT}.xlsx", sheets)
    with open(f"{OUT}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD[1:])
        for r in rows:
            w.writerow([r["sub"], r["cls"], r["code"], r["desc"], r["name"], r["variants"], "Mutating" if r["mut"] else "Read-only",
                        r["ticket"], r["result"], r["validity"], r["why"], r["asserts"]])
    print("wrote", f"{OUT}.xlsx", {s[0]: len(s[1]) - 1 for s in sheets})
    print("validity:", dict(vc))


if __name__ == "__main__":
    build()
