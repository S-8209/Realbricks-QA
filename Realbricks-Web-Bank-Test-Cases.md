# Web Bank Accounts: Test Cases (Regression and Automation)

**Product:** Realbricks web app
**Areas:** Add bank at the end of onboarding, Buy Now without a bank, Account > Payment Methods (add, delete, primary, 60-day wait)
**Environment:** Staging (`https://www.staging-fe.realbricks.com`), version V 4.73. Bank linking uses the Plaid sandbox, so it can only run on staging.
**Prepared:** 2026-12-06
**Scope:** Web. The mobile app has its own add-bank tests and is out of scope.

**How to read this:** Observed behaviour and rules confirmed by the team are stated plainly. Anything not yet seen on staging is marked **(confirm)**.

**Priority:** P1 = money movement, wrong bank data or a blocked purchase. P2 = main function. P3 = cosmetic or low risk.

---

## 1. What was observed on staging

| Area | Observation |
|---|---|
| Onboarding, link-bank page | After the Dwolla terms the app opens `/sign-up/linkbank`. It shows **Connect bank** and **I'll do this later**. |
| Connect bank | A Realbricks dialog ("Realbricks uses Plaid to link your bank") with a **Continue** button opens first. Plaid opens after it and can take several seconds to render. |
| Plaid sandbox | Optional phone screen ("Continue without phone number"), choose a bank, then in the bank window: Sign in, Get code, Submit, choose an account (Plaid Checking, Plaid Saving), Continue, Connect account information, then **Finish without saving**. |
| Success | A "Bank added successfully." message appears. |
| Payment Methods | Account menu > Payment Methods (`/account/payment`). Heading "Payment Methods", section **Bank Accounts**, text "Purchase shares and transfer funds from Realbricks directly to your bank." |
| Bank row | Bank name and masked number (for example `Chase ***0000`), a green **Primary** tag, a **…** menu and an **Add new** link below the list. |
| Row menu, one bank | The only bank is Primary and its menu has one option, **Delete linked account**. |
| Row menu, two banks | The Primary row has **Delete linked account**. The other row has **Make primary payment method** and **Delete linked account**. |
| 60-day rule | Choosing Delete linked account on a bank added less than 60 days ago shows a red message: "A bank can only be removed after 60 days from the date it was added." The bank stays. |
| Buy Now without a bank | Team: the add-bank pop-up opens. |
| Where it is stored | Table `public."DwollaUserFundingSource"`: `createdAt` (date the bank was added), `isPrimarySource`, `deletedAt` (set when deleted), `deleteRequestedAt`, `isDeleteApproved`, `isAddApproved`. One row per bank. A row with `brandName` DWOLLA and no last four digits also exists per user and is not a bank shown on the page. |

---

## 2. Test data

| Account | Needed for |
|---|---|
| New individual, onboarding finished, no bank | Buy Now without a bank, add from Payment Methods |
| New entity, onboarding finished, no bank | Same, for the entity flow |
| Investor with one bank (it is Primary) | Primary bank rules, delete blocked |
| Investor with two or more banks | Changing the primary bank, deleting a non-primary bank |
| Investor with two banks, one added more than 60 days ago and one added less than 60 days ago | 60-day rule. Move `createdAt` back in the database to age a bank (needs a write, so ask before running) |
| Investor with a pending transfer or order using a bank | Delete while in use **(confirm)** |
| Second investor | Access control |

---

## 3. Add a bank at the end of onboarding

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| BNK-01 | P1 | Link a bank during onboarding (individual) | Finish onboarding up to the link-bank page. Click Connect bank, Continue, and complete the Plaid sandbox flow. | "Bank added successfully." The bank appears later in Payment Methods and is marked Primary. |
| BNK-02 | P1 | Link a bank during onboarding (entity) | Same as BNK-01 for an entity account. | Same result. |
| BNK-03 | P1 | First bank becomes Primary | After BNK-01, open Payment Methods. | One bank, tagged Primary. |
| BNK-04 | P2 | "I'll do this later" | On the link-bank page, click I'll do this later. | The user reaches the app. No bank is added. Account is usable for browsing **(confirm what is blocked)**. |
| BNK-05 | P2 | Close the Realbricks dialog or Plaid without finishing | Open Connect bank, then close the dialog, or close Plaid half way. | The user returns to the link-bank page. No bank is added. No error message. |
| BNK-06 | P2 | Plaid sandbox account choice | In the bank window choose Plaid Saving instead of Plaid Checking. | Bank is added, or a clear message if savings accounts are not allowed **(confirm)**. |
| BNK-07 | P2 | Plaid login error | In the sandbox bank window use the "INSUFFICIENT_CREDENTIALS" or "ACCESS_NOT_GRANTED" error options. | Clear message. The user can try again. No bank is added. |
| BNK-08 | P2 | Refresh during linking | Refresh the page while Plaid is open. | The user is back on the link-bank page. No half-added bank. |
| BNK-09 | P3 | Linking works after a failed first attempt | Cancel once, then link a bank. | Second attempt succeeds. Only one bank is added. |

## 3A. KYC outcome decides whether the bank step follows onboarding

When the user is verified automatically (KYC), the link-bank page opens right after onboarding (after the Dwolla terms) and the user can add a bank there. On staging a new account is verified within about a second: `DwollaUserInfo.customerStatus` = `verified`, `User.isKYCVerified` = true, `User.amlStatus` = "Auto Approved". Other `customerStatus` values on staging: `document` (86 accounts), `retry` (22), `suspended` (8), `pending` (1), and empty (169). What the user sees for each of those is **(confirm)**.

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| KYC-01 | P1 | Verified individual gets the link-bank page straight after onboarding | Sign up as an individual with details that pass KYC. Finish onboarding up to and including the Dwolla terms. | The app opens `/sign-up/linkbank` by itself, with **Connect bank** and **I'll do this later**. The account is verified (`customerStatus` verified, `isKYCVerified` true, `amlStatus` Auto Approved). |
| KYC-02 | P1 | Verified entity gets the link-bank page straight after onboarding | Same as KYC-01 for an Entity/Trust account. | Same result. |
| KYC-03 | P1 | The bank is added from that page | From KYC-01, click Connect bank and complete the Plaid sandbox flow. | "Bank added successfully." The bank is listed in Payment Methods, is the only bank and is Primary. |
| KYC-04 | P1 | Bank and wallet are marked verified | After KYC-03, read the bank list (`GET /api/v1/payment/funding-sources`). | The bank and the wallet have `bankVerificationStatus` "Verified". |
| KYC-05 | P2 | Skipping the bank step | From KYC-01, click I'll do this later. | The user reaches the marketplace. No bank is added. Buy Now then opens the add-bank dialog (BUY-01). |
| KYC-06 | P2 | Page is not skippable by URL for a user who is not verified | Open `/sign-up/linkbank` directly as a user whose `customerStatus` is not verified. | The page is not shown, or a clear message is shown **(confirm)**. No bank can be linked. |
| KYC-07 | P1 | Not verified (`document`, `retry`, `pending`) | Finish onboarding with an account whose KYC needs documents or a retry. | The link-bank page does not open right after onboarding **(confirm what the user sees: waiting message, upload request or home page)**. |
| KYC-08 | P1 | Suspended | Finish onboarding with an account that KYC suspends. | The user cannot add a bank or buy **(confirm the message)**. |
| KYC-09 | P1 | Account is verified after the first review | Take a KYC-07 account and verify it (admin step or webhook). Log in again. | The link-bank step becomes available, and the bank can be added **(confirm how the user gets back to it)**. |
| KYC-10 | P2 | Leaving the link-bank page | In KYC-01 close the tab on the link-bank page, then log in again. | The user is asked to finish setting up the account ("Complete Account Setup") and can add the bank from there **(confirm)**. |
| KYC-11 | P2 | Refresh on the link-bank page | In KYC-01 reload the page. | The same page opens. No bank is added twice. |

## 4. Buy Now on a primary offering without a bank

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| BUY-01 | P1 | Buy Now without a bank | Log in as a user with no bank. Open a primary offering and click Buy Now. | The add-bank pop-up opens. No order is created. |
| BUY-02 | P1 | Add a bank from the pop-up | In the pop-up link a bank through Plaid. | "Bank added successfully." The bank is Primary. The user returns to the purchase **(confirm: same offering and amount kept)**. |
| BUY-03 | P1 | Buy Now after adding a bank | Complete BUY-02 and continue. | The bank is selected as the payment source. The order can be placed. |
| BUY-04 | P1 | Close the pop-up without adding a bank | In BUY-01 close the pop-up. | No order is created. The user stays on the offering. |
| BUY-05 | P2 | Buy Now with a bank | Log in as a user with a bank. Click Buy Now. | No add-bank pop-up. The purchase starts with the Primary bank selected. |
| BUY-06 | P2 | Entity user without a bank | Repeat BUY-01 for an entity account. | Same behaviour as for individuals. |
| BUY-07 | P2 | Deep link to a purchase without a bank | Open the purchase URL directly for a user with no bank. | The same add-bank pop-up applies. The order cannot be placed by skipping it. |

## 5. Payment Methods page

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| PM-01 | P2 | Open from the account menu | Log in, open the account menu, select Payment Methods. | `/account/payment` opens with Payment Methods highlighted. |
| PM-02 | P2 | Page content with a bank | Open the page as a user with one bank. | Heading, intro text, Bank Accounts section, bank row, Add new link. |
| PM-03 | P1 | Bank details match the linked account | Compare the row with the bank that was linked. | Bank name and last four digits match. The full number is never shown. |
| PM-04 | P2 | Empty state | Open the page as a user with no bank. | No bank rows. Add new is shown **(confirm empty text)**. |
| PM-05 | P3 | Common widths | View at 1440, 1024, 768 and 375 px. | No overlap. The … menu and Add new stay usable. |
| PM-06 | P1 | Logged-out user is blocked | Open `/account/payment` without logging in. | Sent to the login page. No bank data is returned. |

## 6. Add a bank from Payment Methods

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| ADD-01 | P1 | Add the first bank | As a user with no bank, click Add new and complete Plaid. | "Bank added successfully." The bank is listed and is Primary. |
| ADD-02 | P1 | Add a second bank | As a user with one bank, click Add new and link another bank. | Two banks are listed. The original stays Primary **(confirm)**. |
| ADD-03 | P1 | Same account added twice | Link the same bank account again. | Rejected with a clear message, or the existing bank is reused. No duplicate row **(confirm)**. |
| ADD-04 | P2 | Cancel from Payment Methods | Click Add new, then close Plaid. | Back on Payment Methods. List unchanged. |
| ADD-05 | P2 | Maximum number of banks | Add banks until the limit **(confirm limit)**. | Add new is hidden or a clear message is shown at the limit. |
| ADD-06 | P2 | New bank is usable straight away | After ADD-01 start a purchase or a wallet transfer. | The bank can be selected **(confirm if a waiting period applies to a new bank)**. |
| ADD-07 | P3 | List refreshes without reloading | Add a bank. | The new row appears without a manual refresh. |

## 7. Delete a linked bank

A bank can be deleted only when the user has at least two banks, the bank is not Primary, and it was added at least 60 days ago (sections 8 and 9).

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| DEL-01 | P2 | Row menu with two banks | Click the … menu on each of two bank rows. | Primary row: Delete linked account. Other row: Make primary payment method and Delete linked account. |
| DEL-02 | P1 | Delete an eligible bank | With two banks, delete the non-primary one that was added more than 60 days ago. | A confirmation is shown **(confirm)**. After confirming, the bank is removed and `deletedAt` is set. The Primary bank is unchanged. |
| DEL-03 | P2 | Cancel the confirmation | Start a delete, then cancel **(confirm there is a confirmation step)**. | Nothing is deleted. |
| DEL-04 | P1 | Deleted bank is gone everywhere | After DEL-02, reload and open a purchase or a transfer. | The bank is not listed anywhere. |
| DEL-05 | P1 | Deleted bank cannot be used from an old page | Keep a purchase page open in a second tab, delete the bank in the first tab, then pay in the second tab. | The payment is refused with a clear message. |
| DEL-06 | P1 | Delete a bank with a pending transfer or order | Use a bank that has a pending transaction. | Blocked or warned **(confirm rule)**. |
| DEL-07 | P1 | Delete request for another user's bank | As user B, send the delete request with user A's bank ID. | Refused. User A's bank is unchanged. |
| DEL-08 | P2 | Delete request fails | Block the delete request. | A clear error. The bank stays in the list. |
| DEL-09 | P2 | Double click on confirm | Click the confirm button twice quickly. | One delete. No error. |
| DEL-10 | P1 | Only one bank | As a user with one bank, choose Delete linked account on it. | The bank is not deleted and the user is told why **(confirm the message)**. |

## 8. Primary bank rules

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| PRI-01 | P1 | Primary bank cannot be deleted | With two banks, choose Delete linked account on the Primary row. | Blocked with a clear message **(confirm the message)**. The bank stays. |
| PRI-02 | P1 | Primary bank cannot be deleted by request | Send the delete request for the Primary bank directly. | Refused by the server. The bank stays. |
| PRI-03 | P1 | A single bank is Primary | A user links one bank. | It is tagged Primary and `isPrimarySource` is true. |
| PRI-04 | P1 | Make a bank Primary | With two banks choose Make primary payment method on the second. | The Primary tag moves. Only one bank is Primary. `isPrimarySource` is true on that row only. |
| PRI-05 | P1 | Delete the old Primary after changing it | After PRI-04, delete the old Primary bank (more than 60 days old). | Allowed. |
| PRI-06 | P2 | Primary is the default payment source | Start a purchase with two banks. | The Primary bank is selected by default. |
| PRI-07 | P2 | Make primary is not offered on the Primary row | Open the menu of the Primary bank. | No Make primary option. |

## 9. 60-day rule: a bank can only be removed 60 days after it was added

Rule (from the app message and the team): a bank cannot be deleted until 60 days after the date it was added. The date is the bank row's `createdAt`. The message is: "A bank can only be removed after 60 days from the date it was added." Whether day 60 itself is allowed, and the time zone, are **(confirm)**.

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| WAIT-01 | P1 | Delete blocked for a new bank | Add a second bank. Right away choose Delete linked account on it. | Red message "A bank can only be removed after 60 days from the date it was added." The bank stays in the list and `deletedAt` stays empty. |
| WAIT-02 | P1 | Day 59 | Move the bank's `createdAt` back to 59 days ago. Try to delete it. | Blocked with the same message. |
| WAIT-03 | P1 | Day 60 | Move `createdAt` back to exactly 60 days ago. Try to delete. | Allowed, or blocked until day 61 **(confirm the boundary and time zone)**. |
| WAIT-04 | P1 | Day 61 | Move `createdAt` back to 61 days ago. Try to delete. | Allowed, if the bank is not Primary and the user has two banks. |
| WAIT-05 | P1 | Blocked on the server too | During the wait, send the delete request directly. | Refused by the server with the same reason. The bank stays. |
| WAIT-06 | P2 | Rule counts from the bank's own add date | User has an old bank and a new bank. Try to delete each. | The old one can be deleted (if not Primary). The new one is blocked. |
| WAIT-07 | P2 | Message is clear | Trigger WAIT-01. | The message is shown as a red notification and goes away. The page stays usable. |
| WAIT-08 | P2 | Rule applies to non-primary banks | Make the new bank Primary, then try to delete the old one younger than 60 days. | Blocked by the age rule, not only by Primary **(confirm which message wins)**. |
| WAIT-09 | P2 | Wait applies per bank and per user | User A adds a bank. User B deletes an older bank. | User B is not affected. |
| WAIT-10 | P2 | Purchases are not affected by the wait | During the wait, buy shares with the Primary bank. | Works. |

## 10. Errors and security

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| SEC-01 | P1 | Bank API without a token | Call the bank list, add and delete endpoints with no token. | 401 or 403. No data. |
| SEC-02 | P1 | Another user's banks | As user B, request user A's bank list or details. | Refused. No bank data returned. |
| SEC-03 | P1 | Full account number never exposed | Check the page, the network responses and the page source. | Only the last four digits appear. |
| ERR-01 | P2 | Bank list request fails | Block the list request and load the page. | A clear error, not a false "no banks" state. |
| ERR-02 | P2 | Plaid fails to load | Block the Plaid script or iframe. | A clear message. The page stays usable. |
| ERR-03 | P2 | Slow network | Throttle the connection and open Payment Methods and Connect bank. | A loading state is shown. No empty flash. |
| ERR-04 | P2 | Session ends during linking | Let the session expire while Plaid is open. | The user is asked to log in again. No half-added bank. |

---

## 11. Suggested smoke set

BNK-01, BNK-03, BUY-01, BUY-02, ADD-02, PRI-04, PRI-01, WAIT-01, SEC-02. The entity and individual sign-up smoke tests already link a bank (BNK-01, BNK-02) but do not check the Primary tag (BNK-03).

**Automated smoke tags** (`test_bank_accounts.py`): BUY-02, ADD-02, SEC-01, SEC-02 and WAIT-05. BUY-02 and ADD-02 add the two banks the three API cases need, so they run together as one chain: one new account, two banks, then the API checks.

**Automated with backdating** (`test_bank_accounts_backdated.py`, DB write approved for staging test accounts): WAIT-02, WAIT-03, WAIT-04, DEL-02 and PRI-05, plus a new case, DEL-09 (a bank with a pending delete cannot be made Primary). Each test moves `createdAt` on one `DwollaUserFundingSource` row (`DBConnector.backdate_bank`: @yopmail.com accounts only, exactly one row or nothing is written).

**What the backdated run found (2026-12-09):**
- Day 59 and day 60 (60 days and a few seconds) are blocked with the 60-day message, in the app and by the server. The first day a delete is accepted is day 61 (WAIT-03 boundary answered).
- At day 61 the app shows a confirmation and accepts the delete, but the bank is **not removed**: it stays in the list and `deletedAt` stays empty. The server records a delete request (`deleteRequestedAt` = today, `isDeleteApproved` = false) that waits for approval. DEL-02 and DEL-04 as written ("removed and `deletedAt` is set", "gone everywhere") therefore do not hold; the tests check the request instead. PRI-05 behaves the same way for the old Primary.
- A bank with a pending delete request cannot be made Primary: "Your bank has been requested for deletion, cannot set to primary account" (DEL-09).
- The list shows nothing to tell the user a delete is pending. To confirm with the team: who approves a delete request, and should the bank be marked as pending?

## 12. Open questions

Answered by the team: Buy Now without a bank opens the add-bank pop-up. The 60-day rule blocks deleting a bank added less than 60 days ago. A single bank is Primary; with two banks the user picks the Primary with Make primary payment method.

Still open:
1. Is day 60 inside or outside the wait, and in which time zone?
2. What do the Primary row and a single bank show when Delete is chosen (message or disabled option)? Which message wins when a bank is both Primary and under 60 days (WAIT-08)?
3. Is there a confirmation step before a delete?
4. What is `deleteRequestedAt` / `isDeleteApproved` / `isAddApproved` for? Does a delete go through an approval step? (Yes: see section 11, the backdated run.) On staging 41 rows have `deleteRequestedAt` set, none have `isDeleteApproved` set.
5. Does Buy Now return to the same offering and amount after a bank is added?
6. Maximum number of banks, and are savings accounts allowed?
7. Is a new bank usable at once, or is there a verification delay?
8. What happens to a bank deleted while a transfer or order using it is pending?
9. What is the empty-state text on Payment Methods when there is no bank?
10. A Wells Fargo bank on the QA test account was deleted three minutes after it was added (`createdAt` and `deletedAt` 2026-07-05 11:11 and 11:14). Was the 60-day rule added after that, or can it be bypassed?

## 13. Automation notes

- Reuse `Add_Bank_flow` (Payment Methods) and the `link_bank` method in `Entity_Sign_Up.py` (onboarding). The onboarding flow now works with the Realbricks Continue dialog, the optional phone step and the bank window steps listed in section 1. `Add_Bank_flow.add_bank_flow` has not been re-checked against these screens and may need the same fixes.
- Plaid renders slowly. Wait for the Plaid frame and for its first button rather than using fixed waits.
- A failed first link attempt can be retried on the same account. Use a fresh account only for the empty-state and Buy Now cases.
- The sign-up rate limit (about 5 per IP on staging) applies to every new account. Cases that need a new account are BNK-01 to BNK-09 and BUY-01 to BUY-04. Reuse one account per module where the order allows.
- The row menu is the third element after the Primary tag. The text **Delete linked account** is stable. A page object `PaymentMethodsPage` should wrap list rows, the Primary tag, the menu and Add new.
- Backdating for WAIT-02 to WAIT-04: move `createdAt` on one row of `public."DwollaUserFundingSource"` (for example `UPDATE ... SET "createdAt" = NOW() - INTERVAL '61 days' WHERE "id" = <bank row id> AND "userId" = <user id>`), the same approach as `backdate_purchase` in `DBConnector`. This is a write: staging test accounts only, and it was approved for this on 2026-12-09. Without it, WAIT-01 and WAIT-05 can still be automated. Never select `plaidAccessToken`, `fundingSourceId` or `routingNumber` in tests or logs.
- Bank API (staging, `Authorization: Bearer <access_token>`): list `GET /api/v1/payment/funding-sources` (banks in `data.banks`: `id`, `lastFourDigit`, `isPrimarySource`, `brandName`); delete `DELETE /api/v1/payment/{id}`; make primary `PUT /api/v1/payment/set-primary/{id}` ("Source is set to Primary"); add `POST /api/v1/user/bank-funding-source` after Plaid. A delete of a bank under 60 days old gives 400 with "A bank can only be removed after 60 days from the date it was added." The page does not send a delete request for the Primary bank, so that rule is enforced in the page; a direct request for it is refused by the server (the 60-day rule also applies while both banks are young).
- API login gives only a temporary token for accounts with a PIN. Use the token from the browser (`localStorage.access_token`) after a normal login.
- Known server defect: `DELETE /api/v1/payment/{id}` returns 500 "Internal server error." for an ID that does not exist, is not a number, or belongs to another user. The bank is not deleted, but the answer should be a 4xx. `PUT set-primary` with an unknown or another user's ID gives a 4xx.
- Checks for Primary and delete state can read `isPrimarySource` and `deletedAt` from the same table (read only).
- KYC-01 to KYC-04 are automated in `test_onboarding_bank.py` (individual and entity). KYC-06 to KYC-09 need accounts that KYC does not verify automatically, which need a test user in each state (`document`, `retry`, `suspended`) or an admin step.
- KYC state can be read (read only) from `public."DwollaUserInfo"."customerStatus"`, `public."User"."isKYCVerified"` and `"amlStatus"`.
- Never delete accounts by hand. Delete only banks, through the app.
