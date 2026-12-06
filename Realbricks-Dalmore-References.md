# "Dalmore" references on the Realbricks platform

**Checked:** staging 2026-12-03, production 2026-12-04. Read-only. Production was checked without logging in.

**Summary:** production still names Dalmore Group LLC as broker-dealer in two places: the public home page and the Secondary Listing Agreement.

**Scope of this list:** items present in production. Items found on staging but absent from the same area in production are left out.

## A. Broker references in production (to fix)

| # | Where | Production | Staging |
|---|---|---|---|
| 1 | Home page disclaimer | 4 mentions. Names Dalmore Group LLC, 525 Green Pl., Woodmere, NY 11598. The page also mentions North Capital once. | Not found |
| 2 | Secondary Listing Agreement | 24 mentions, plus 1 of North Capital | 24 mentions |

The production app code holds 8 mentions, as two copies of the disclaimer in item 1. Where the second copy is displayed has not been confirmed. The staging app code holds none.

Existing disclaimer wording that needs replacing:

> All securities related activity is conducted through Dalmore Group LLC, a registered broker-dealer and member of FINRA/SIPC, located at 525 Green Pl. Woodmere, NY 11598. You can review the brokercheck for Dalmore. An up-to-date Dalmore Form CRS is available.

## B. Property name (not the broker, no change needed)

| # | Where | Production | Staging |
|---|---|---|---|
| 3 | Secondary Market property "Dalmore": name and images | Property ID 6 | Property ID 262 |

## C. Found on staging, not yet checked on production

These need a production login, so it is unknown whether they apply.

| # | Where | Staging finding |
|---|---|---|
| 4 | Trade confirmation PDFs | 8 of 8 checked name Dalmore |
| 5 | Subscription agreement PDFs | 8 of 9 checked name Dalmore. The one dated 12/03/2026 does not. |

## D. Production areas checked with no mention

- Legal documents: Privacy Policy, Terms of use, Cookie policy, Regulation A Investment Disclosure, Electronic Funds Transfers Agreement and Disclosure, Data Privacy, Referral Agreement, SMS Communications Policy, Other disclosure.
- Primary property list and FAQ.
- www.realbricks.com home page and Offering Circular page.

## E. Not checked

- Anything on production behind login.
- Admin panel.
- Platform emails and the mobile app.
- SEC filings linked from property pages.
- Database records.

## F. Next steps

- [ ] Confirm with compliance or legal which broker-dealer applies now, and from what date.
- [ ] If North Capital applies, update the home page disclaimer (item 1).
- [ ] Update the Secondary Listing Agreement (item 2), and check whether users must accept it again.
- [ ] Check a production trade confirmation and subscription agreement (items 4 and 5).
