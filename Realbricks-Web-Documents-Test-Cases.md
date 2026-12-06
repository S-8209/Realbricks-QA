# Web Documents Page: Test Cases (Regression and Automation)

**Product:** Realbricks web app
**Page:** Account > Documents (`/account/documents`)
**Environment:** Staging (`https://www.staging-fe.realbricks.com`), version V 4.73
**Prepared:** 2026-12-03
**Scope:** Taxes, Account Statements, Trade Confirmations and Subscription Agreements. Mobile app is out of scope.

**How to read this:** Page text, filters and options below were observed on staging with one account. Expected behaviour that could not be observed (downloads, populated Taxes, Statements and Agreements, date rules) is marked **(confirm)**.

**Priority:** P1 = security, wrong financial data or a blocked download. P2 = main function. P3 = cosmetic or low risk.

---

## 1. Test data

| Account | Needed for |
|---|---|
| Investor with buy and sell trades, some older than 30, 60 and 90 days | Trade confirmations and filters |
| Investor with more than 10 trade confirmations | Pagination (the list is requested 10 per page) |
| Investor with at least one subscription agreement | Subscription Agreements |
| Investor with a tax form | Taxes |
| New investor with no activity | Empty states |
| Second investor | Access control |
| Entity investor | Entity name on documents |

---

## 2. Page access and layout

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| DOC-01 | P2 | Open from the account menu | Log in, open the account menu, select Documents, enter the PIN if asked. | `/account/documents` opens and Documents is highlighted in the side menu. |
| DOC-02 | P2 | Four sections are shown | Open the page. | Taxes, Account Statements, Trade Confirmations and Subscription Agreements appear in that order. |
| DOC-03 | P1 | Logged-out user is blocked | Open the URL without logging in. | User is sent to the login page. No document data is returned. |
| DOC-04 | P1 | Wrong PIN | Open the page and enter a wrong PIN when asked. | Documents are not shown. An error appears. Attempts are limited **(confirm limit)**. |
| DOC-05 | P2 | Refresh and direct URL | Refresh the page, then open the URL in a new tab. | Page loads again, with the PIN asked as per the PIN rule **(confirm)**. |
| DOC-06 | P3 | Common widths | View at 1440, 1024, 768 and 375 px. | No overlap or cut-off text. Tables stay usable. |

## 3. Taxes

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| TAX-01 | P2 | Empty state | Open with an account that has no tax form. | "No tax documents found" and "All tax forms will appear here once available." |
| TAX-02 | P1 | Tax form is listed and downloads | Open with an account that has a tax form. Download it. | Form is listed with its year **(confirm columns)**. The file opens and is not empty. |
| TAX-03 | P1 | Tax form content is correct | Compare name, year and amounts with the backend record. | All values match. Tax ID is masked **(confirm)**. |

## 4. Account Statements

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| ST-01 | P2 | Default state | Open the page. | Start Date and End Date are empty. Apply is disabled. The text "Please select start date and end date to generate account statement." is shown. |
| ST-02 | P2 | One date only | Select only a start date, then only an end date. | Apply stays disabled in both cases **(confirm)**. |
| ST-03 | P1 | Valid range | Select a range containing transactions. Click Apply. | A statement is generated or listed and can be downloaded **(confirm format)**. |
| ST-04 | P1 | Statement content | Compare the statement with Balances & Transactions for the same range. | Every transaction, amount, fee and balance matches. |
| ST-05 | P1 | Range boundaries | Choose a range that starts and ends on days with transactions. | Transactions on both boundary days are included, in the user's time zone **(confirm time zone)**. |
| ST-06 | P2 | Same start and end date | Select one day for both. | Statement covers that day, or a clear message is shown **(confirm)**. |
| ST-07 | P2 | End before start | Select a start date, then try an earlier end date. | The earlier date cannot be selected, or Apply stays disabled with a message. |
| ST-08 | P2 | Future dates | Try to select a future date. | Future dates are disabled **(confirm)**. |
| ST-09 | P2 | Range with no activity | Select a range before the account existed. | Clear empty message or an empty statement. No error. |
| ST-10 | P3 | Change dates after Apply | Apply, then change a date and apply again. | Result reflects the new range only. |

## 5. Trade Confirmations

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| TC-01 | P2 | Default filters | Open the page. | Time Period is "Last 30 days" and Trade Type is "All". |
| TC-02 | P2 | Filter options | Open both filters. | Time Period: Last 30 days, Last 60 days, Last 90 days, All time. Trade Type: Buy, Sell, All. |
| TC-03 | P2 | Columns and order | View the list. | Columns are Date, Trade, Principal amount, plus a download icon. Newest first **(confirm)**. |
| TC-04 | P1 | Rows match the database | Compare the list with the user's completed trades. | Each completed trade appears once, with the right date, side and principal amount. |
| TC-05 | P1 | Pending, cancelled and rejected orders | Check an account with such orders. | They have no confirmation **(confirm rule)**. |
| TC-06 | P1 | Partial fills | Use an order filled in several parts. | One confirmation per fill, or one per order **(confirm rule)**. Amounts add up to the filled total. |
| TC-07 | P2 | Time period boundaries | Use trades 29, 31, 59, 61, 89 and 91 days old. Apply each period. | Each period shows only trades inside it. All time shows all. |
| TC-08 | P2 | Trade type filter | Select Buy, then Sell. | Only matching trades are shown. Primary buys are labelled correctly **(confirm label)**. |
| TC-09 | P2 | Combined filters | Combine each time period with each trade type. | Result satisfies both filters. |
| TC-10 | P2 | No results | Choose filters with no matching trades. | Empty message, with no leftover rows or page numbers. |
| TC-11 | P2 | Pagination | With more than 10 results, move between pages. | 10 per page. The "x-y of z results" count is correct. No row repeats or is skipped. |
| TC-12 | P2 | Filter change from a later page | Go to page 2, then change a filter. | List returns to page 1. |
| TC-13 | P1 | Download | Click the download icon on a Buy row and a Sell row. | The correct file downloads, opens and is not empty. |
| TC-14 | P1 | Confirmation content | Open a downloaded file. | Investor, property, date, side, shares, price, principal, fees and total match the trade. |
| TC-15 | P3 | Amount format | Use amounts of $1,000 or more and amounts with cents. | Dollar sign, thousands separator and two decimals. |

## 6. Subscription Agreements

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| SA-01 | P2 | Default filter and options | Open the page and open Time Period. | Default is "Last 30 days". Options are Last 30, 60, 90 days and All time. |
| SA-02 | P2 | Empty state | Choose a period with no agreements. | "No subscription agreements found." is shown. |
| SA-03 | P1 | Agreements are listed | Use an investor with primary purchases. | One entry per agreement, with the right property and date **(confirm columns)**. |
| SA-04 | P1 | Download and content | Download an agreement. | The signed agreement opens, with the right investor, property, shares and amount. |
| SA-05 | P2 | Time period filter | Apply each period. | Only agreements inside the period are shown. |
| SA-06 | P2 | Filters are independent | Change the Time Period here. | Trade Confirmations filters and rows do not change. |

## 7. Security and errors

| ID | Priority | Title | Steps | Expected result |
|---|---|---|---|---|
| SEC-01 | P1 | Another user's document | As user B, request user A's document link or ID. | Request is refused. No file or details are returned. |
| SEC-02 | P1 | Document link after logout | Copy a download link, log out, open it. | Link does not return the file, or expires within the agreed time **(confirm)**. |
| SEC-03 | P1 | API without a token | Call the trade confirmation and purchase agreement endpoints with no token. | 401 or 403. No data. |
| SEC-04 | P2 | Tampered paging or dates | Send a huge `limit`, a negative `page` or invalid dates. | Validation error or safe limit. No server error. |
| ERR-01 | P2 | List request fails | Block the list request and load the page. | A clear error is shown, not a false "no documents" message. |
| ERR-02 | P2 | Download fails | Block the download request. | A clear message. The page stays usable. |
| ERR-03 | P3 | Slow network | Throttle the connection. | A loading state is shown. No flash of the empty state. |

---

## 8. Suggested smoke set

DOC-02, DOC-03, ST-01, ST-03, TC-04, TC-13, SA-04, SEC-01.

## 9. Open questions

1. Which accounts on staging have tax forms and subscription agreements?
2. What are the format and date rules for account statements (maximum range, time zone)?
3. Is a trade confirmation created per order or per fill?
4. Which order statuses and markets produce a confirmation?
5. How long does a download link stay valid?
6. What is the wrong-PIN attempt limit?

## 10. Automation notes

- Python and Playwright with a `DocumentsPage` page object, following the existing project layout.
- Check list contents against the database or API, not against fixed values, because the 30, 60 and 90 day windows move each day.
- Save downloads with `page.expect_download()`, if the icon triggers a browser download **(confirm)**, and read the PDF text to check content.
- Case IDs in this file are separate from the `TC-` IDs in RDS-1056. Prefix them (for example `DOCS-TC-01`) if both are tracked in one tool.
