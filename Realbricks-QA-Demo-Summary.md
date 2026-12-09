# Realbricks QA Automation: Demo Summary

Written for: the PM, as a walkthrough of what is automated, what is not, and what we found.
Environment: staging (front end and API). Stack: Python, Playwright, pytest, page objects.
Snapshot taken 2026-12-07. Nothing in this document was re-run on that date unless noted.

## 1. The headline

- **528 automated tests** in the suite; **81 are tagged `smoke`** (the set to run before a production release).
- Smoke sets: sign-up 13 tests (about 4 min), bank 5 tests (about 2 min). Secondary market: 43 tests share the same tag.
- Every area has a written test-case document next to the code, so coverage can be audited, not just trusted.
- The suite found **real product defects** (section 4).

## 2. Completed (safe to demo)

| Area | Automated tests | Last known result | Notes |
|---|---|---|---|
| Sign-up (individual), incl. referral RDS-1056 | 24 + 37 | smoke set passes | Referral codes, rate limit, Tor/IP checks |
| Sign-up cases from the test-case document | 23 | 15 pass, 5 fail on staging (real defects) | Failures are findings, not test bugs |
| Entity sign-up and onboarding (end to end) | 36 | passes | Order: sign-up, email, PIN, documents, address, KYC, terms, link bank |
| Entity documentation upload (P-13, N-12, N-13, N-14) | 8 | 8 passed | File types, size limits, EIN format |
| Bank accounts: UI and API (Buy Now without a bank, add, delete, Primary, 60-day rule, security) | 25 | 22 pass, 3 fail (server defect) | Bank smoke set of 5 passes |
| KYC, link-bank page right after onboarding, bank saved as Primary and Verified | 2 | passes (about 2 min) | One individual, one entity |
| Documents page, portfolio, property detail, My Assets, admin, secondary market | in the 528 total | see regression runner | Committed earlier |

Supporting material: test-case documents for Documents page, Bank (about 74 cases), Dalmore references; a mobile test suite; the GitHub Actions setup on branch `ci/github-actions-setup`.

## 3. Pending

**Needs something from us or the team before it can be automated**

| Item | What is blocking it |
|---|---|
| Bank cases that need a bank older than 60 days (WAIT-02 to WAIT-04, DEL-02, PRI-05) | Needs the bank's added-date moved back, which is a database write. Not done without approval |
| KYC-05 to KYC-11 (users who are not verified automatically, suspended, or need an admin step) | Needs such accounts or an admin action |
| Sign-up cases P-09, P-10, P-14, N-10, N-17, E-14, E-21 | Not yet written |
| RDS-1096 (Secondary Market re-attestation) | 18 web tests exist but are **uncommitted** and were **not run in this snapshot**. The mobile case list is not in the repo, so the pending count cannot be stated |
| Push to GitHub (Sim-sagar/Realbricks-QA) | Not pushed. Needs GitHub sign-in from the user's own terminal or VS Code |
| Dalmore shared doc update | The docs connector was disconnected |

**Housekeeping**

- Uncommitted: RDS-1096 test and page object, `create_pool_users.py`, `create_property.py`. `scratch_test_db.py` is a scratch file and should not be committed.
- Commit author email is the old account's.

## 4. Defects found by the automation (the strongest part of the demo)

| ID | Finding |
|---|---|
| E-15 | No message is shown when the sign-up request fails |
| E-17 | A logged-in user sees a blank sign-up form |
| E-11 | Accented names are rejected |
| E-07 | Double-clicking sign-up sends a second request |
| E-01 | Promo code PREACHERSUPPORT rejected (may only be missing on staging) |
| Bank API | `DELETE /api/v1/payment/{id}` returns 500 "Internal server error." for an unknown, non-numeric or another user's ID, where it should be 4xx |
| Rate limit | Staging caps sign-ups at about 5 per IP (failures included), so sign-up smoke runs clear the cache first |

## 5. Also done this week: test data

- Property **Margaret Gardner** (staging, id 304) was filled from 6% to **95%** (950 of 1,000 shares) using primary purchases from 10 existing users, run in parallel across separate browsers. The per-investor cap is 9.8%, which is why a tenth user was needed.

## 6. Suggested 10-minute demo flow

1. **Show the map (1 min):** the test-case documents, then the 528 / 81 numbers.
2. **Run a smoke set live (2 to 4 min):** `HEADLESS=true pytest -m smoke realbricks/test/bank/test_bank_accounts.py` (5 tests, about 2 min), or show a recorded run if staging is slow.
3. **Show one end-to-end flow (3 min):** entity sign-up through to the bank linked, or the KYC test that lands on the link-bank page.
4. **Show a failing test that is a real bug (2 min):** E-15 or the bank delete 500. This is the point of the work.
5. **Close with pending and asks (1 min):** section 3.

Run commands use `HEADLESS=true` so a browser window does not open. Staging is slow at times, so keep a recorded run as a backup.

## 7. Decisions we need from the PM

- Approve a one-time **database write** to backdate a bank's added date, so the 60-day cases can be automated? Or provide a test bank older than 60 days.
- Share the RDS-1096 mobile case list so web coverage can be counted exactly.
- Who owns fixing the five sign-up findings and the bank-delete 500?
