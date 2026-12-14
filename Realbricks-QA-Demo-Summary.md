# Realbricks QA Automation: Demo Summary

Written for: the PM, as a walkthrough of what is automated, what is not, and what we found.
Environment: staging. Tools: Python, Playwright, pytest.
Status as of 2026-12-14. Primary market tests that do not change data, and the four after-settlement checks, were run on 2026-12-14. Other results are from 2026-12-09 and 2026-12-10.

## 1. The headline

- **527 automated web tests**, plus 45 mobile tests.
- **93 are tagged `smoke`**, the set meant to run before a production release.
- Tests are now grouped by **product area** instead of by ticket, and can still be selected by ticket.
- **379 passed, 15 failed, 25 were skipped or are known issues, and 108 have not been run** in this round.
- **Primary market and portfolio have been run in full**, including tests that place orders.

These are the latest results from many runs and rechecks, not one clean run. The mobile tests were not run.

**Important:** on 2026-12-10 the secondary market Trade form stopped opening for our test accounts (section 3). The secondary passes below are from before that, and many of those tests would fail today.

## 2. Where each area stands

| Area | Tests | Passed | Failed | Skipped | Not run |
|---|---|---|---|---|---|
| Primary market | 72 | 59 | 7 | 6 | 0 |
| Portfolio, balances and transactions | 45 | 40 | 0 | 5 | 0 |
| Profile | 89 | 86 | 0 | 2 | 1 |
| Property detail | 23 | 18 | 0 | 4 | 1 |
| Admin | 36 | 34 | 0 | 0 | 2 |
| Login and password reset | 13 | 11 | 2 | 0 | 0 |
| Sign-up (individual, entity, referral) | 128 | 84 | 1 | 4 | 39 |
| Secondary market | 88 | 47 | 5 | 4 | 32 |
| Bank accounts | 32 | 0 | 0 | 0 | 32 |
| End-to-end journey (sign-up to first purchase) | 1 | 0 | 0 | 0 | 1 |
| **Total** | **527** | **379** | **15** | **25** | **108** |

Of the 15 failures, 11 are differences between what the app does and what the test expects, 3 are pages that timed out, and 1 is test data.

Portfolio results are from before staging renamed some column headings (for example "Total Value") and have not been rerun since.

## 3. Things to look at

None of these is a confirmed defect yet unless section 4 lists it.

**Highest priority**

| Finding | Why it matters |
|---|---|
| Secondary Trade form does not open: the PIN is accepted, then nothing happens | Would block buying and selling. Needs checking by hand |
| Double-click on "Place order" sends two create requests (one order shows) | Risk of a duplicate payment. Check the payment records |
| Total Account Value includes a pending order ($100 shown, $70 expected, seen 2026-12-10) | The test case document says completed shares only |

**Also open**

| Area | Finding |
|---|---|
| Primary | The success screen shows shares and price, but not the fee or total paid |
| Primary | Transaction history shows $50.00 for an order that cost $52.50 with the fee |
| Primary | A pending order has no cancel action on the web |
| Portfolio | A new account does not show the expected empty-portfolio text |
| Secondary | The $10 minimum share price message does not appear |
| Secondary | Re-attestation (RDS-1096): entered values are lost without a warning |
| Login | An account accepts PIN 0000. To confirm whether that is its real PIN |
| Test data | The max-shares purchase needs more wallet money than the test account has |

Three tests also timed out: forgot password and two secondary price checks.

## 4. Known defects

| ID | Finding |
|---|---|
| E-17 | A logged-in user sees a blank sign-up form (seen again 2026-12-10) |

Found in earlier runs and **not rechecked** in this round:

| ID | Finding |
|---|---|
| E-15 | No message is shown when the sign-up request fails |
| E-11 | Accented names are rejected |
| E-07 | Double-clicking sign-up sends a second request |
| E-01 | Promo code PREACHERSUPPORT is rejected (may only be missing on staging) |
| Bank API | Deleting an unknown or another user's bank returns a server error (500) instead of "not allowed" or "not found" |

## 5. Not yet covered

| Item | Status |
|---|---|
| Referral bonus shares, cancelled orders, liquidated property in the portfolio | No tests. Need data set up and, for the first two, a product rule |
| Portfolio info tooltips | No test. Needs the approved text |
| Pending-order checks in My Assets, including pending and completed orders in one property | Skipped on 2026-12-14: the orders are settled. Need a new pending order |
| Payment failure, settlement failure, refunds | Tested by hand |
| Bank cases that need a bank older than 60 days | Tests are written. They change a date in the staging database and have not been run |
| KYC-05 to KYC-11 | Need special accounts or an admin action |
| Sign-up cases P-09, P-10, P-14, N-10, N-17, E-14, E-21 | Not yet written (as of 2026-12-07) |
| Bank, sign-up, secondary and journey tests that change data | Not run in this round |
| Mobile, including RDS-1096 | Not run. The mobile case list is not available to compare against |
| New test structure | On a separate branch, not yet merged |

## 6. Suggested 10-minute demo

1. **The map (2 min):** the area table above and the test case documents.
2. **Live run (2 min):** `HEADLESS=false pytest realbricks/test/auth/test_login.py`. Expect 11 passes and the PIN 0000 failure.
3. **A real defect (2 min):** `HEADLESS=false pytest realbricks/test/signup/test_individual_signup_cases.py -k e17`.
4. **A recorded report (2 min):** Portfolio or Profile results.
5. **Open items and asks (2 min):** sections 3 and 7.

Do not run secondary trading or sign-up tests live: staging allows only about 5 sign-ups per connection. Rehearse both commands and keep a recording in case staging is slow.

## 7. Decisions we need from you

- Should a pending order count in Total Account Value?
- Should the success screen and transaction history include the $2.50 fee?
- Should a pending order be cancellable on the web?
- Can primary shares be sold on the secondary market? The test case document says both yes and no.
- Can we change a bank's added date in the staging database for the 60-day cases? If not, can we get a test bank older than 60 days?
- Can you share the RDS-1096 mobile case list?
- Who owns checking the Trade form and double-click findings, and fixing the defects in section 4?
