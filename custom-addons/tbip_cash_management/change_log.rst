18.0.0.1 (15-May-2026) **JA-ZB
==========================================================
Created the module for cash management

18.0.0.2 (26-May-2026) **JA-ZB
==========================================================
1. Added a remaining budget field in annualcash plan lines
2. Added extra planning method for Annual Cash Plan and changed the UI vew and distribution logic accordingly
3. Created menu and view for national mnthly consolidation

18.0.0.3 (26-May-2026) **JA-ZB
==========================================================
1. Modified the annual cash plan model so that it can be use for public debt annual cash plan

18.0.0.4 (27-May-2026) **JA-ZB
==========================================================
1. No fetch from commitment button needed in Type= Revenue
2. Seperate planning methods for expense revenue and debt
3. Trend based planning method - if planning method is set as trend based a field should appear to set how many no. of years
4. When monthly cash plan is created from Annual cash plan it goes in approved state should be handled the way tier validation goes
5. Monthly Cash plan - when year and month is selected without organization proper validation should appear
6. Annual Cash Plan Revenue sequence - ARF/T1, ARF/T2, similar to monthly
7. In analytic.accounts add Is debt only one would be present that dept should be loaded in debt cash plan by default along with current year as fiscal year
8. Seperate menus for grant debt

18.0.0.5 (29-May-2026) **JA-ZB
==========================================================
1. A new model for national consolidated cash plans
2. New menu for debt cash plans
3. Consolidated debt cash plans

18.0.0.6 (2-June-2026) **JA-ZB,MS-ZB
==========================================================
1. Monthly debt plan creation from debt pan approval
2. Menu renaming National consolidation
3. Monthly Cash lan Validation mdification
4. Cash limit release plan, validation and compute method modifications

18.0.0.7 (5-June-2026) **JA-ZB
==========================================================
1. Changed the menu positions
2. Updated the monhly debt plan creation from public debt plan approval
3. Corrected the context of monthy cash limit plan

18.0.0.8 (12-June-2026) **JA-ZB
==========================================================
1. Added trend based distribution functionality in annual cash plan model
2. Added commitment based fetching functionality in annual cash plan model
3. Resolved bugs

18.0.0.9 (17-June-2026) **JA-ZB
==========================================================
1. Changed the fech from budget functionality in annual cash plan - Now budget.distribution.t1 model is used for the data
2. Created a new model for borrowing limit display

18.0.0.10 (25-June-2026) **JA-ZB
==========================================================
1. Created a dedicated menu for cash management model

18.0.0.11 (08-July-2026) **SR-ZB
==========================================================
Function for cash plan checking.

18.0.0.12 (14-July-2026) **JA-ZB
==========================================================
1. Added remaining balance field in monthly cash plan lines to validate against vendor bills
2. Added weekly utilized amount and weekly balance in cash limit release plan to validate against vendor bills and payments
3. Corrected previous quarter monthly cash plan opening error - non-existing month selection
4. Customised res.partner.bank for cash position developement

18.0.0.13 (15-July-2026) **SR-ZB
==========================================================
include fiscal year also for monthly cash plan checking.

18.0.0.14 (18-July-2026) **SR-ZB
==========================================================
Cash plan monthly and weekly exclude for account not in expense type.

18.0.0.15 (20-July-2026) **JA-ZB
==========================================================
1. Added cash position wizard and HTML view to show ledger balance of accounts
2. Added PDF and XLSX report for them to download

18.0.0.16 (20-July-2026) **SB
==========================================================
1. Hided Account Holding Entty & balance Ledger fields

18.0.0.17 (22-July-2026) **DB
==========================================================
1. Fetch the Values from Disbursement schedule
2. Added Record rule for annual.cash.plan and monthly.cash.plan
3. Added tbip_dmfas_integration dependency

18.0.0.18 (22-July-2026) **DB
==========================================================
1. Updated Record rule for cash plan
2. Fetch commitment values for Public debt cash plan 

18.0.0.19 (23-July-2026) **DB
==========================================================
1.Record rule for cash limit release plan

18.0.0.20 (26-July-2026) **SR-ZB
==========================================================
no need of cash plan limit release validation.

18.0.0.21 (27-July-2026) **JA-ZB
==========================================================
1. Changed Borrowing limit menu location
2. Corrected the button visibility based on states
3. Created a configuration and settings menu for cash management
4. Moved cash plan distribution method to cash plan control block in settings
5. Added budget distribution expiry validation in monthly cash plan creation


18.0.0.22 (28-July-2026) **JA-ZB
==========================================================
1. Made annual and monthly cash plan lines not editable or creatable
2. Updated remaining method correction in annual cash plan

18.0.0.23 (29-July-2026) **JA-ZB
==========================================================
1. Changed the revision logic for annual cash Plan 

18.0.0.24 (30-July-2026) **JA-ZB
==========================================================
1. Added multi headers for cash plan o2m fields for year based grouping

18.0.0.25 (30-July-2026) **JA-ZB
==========================================================
1. Moved Monthly cash plan logic to Consolidated cash plan
2. Consolidated cash plan now checks for annual cash plans of t2 segments exists, 
    if no asks to create, if in draft asks to approve

18.0.0.26 (31-July-2026) **AM-ZB
==========================================================
1.Correct menu names and reorganize menu order

18.0.0.27 (03-AUG-2026) **DB
==========================================================
1.Fetch the values from Disbursement schedule - code correction and fetch the currency converted amount

18.0.0.28 (03-AUG-2026) **JA-ZB
==========================================================
1. Added 3 new fields in monthly cash plan lines - Quarterly Cash pla balance, Actual budget, Practical budget
2. Corrected cash limit release creation gap logic - weekends not need to included
3. Corrected the name fetching for consolidation validation

18.0.0.29 (06-AUG-2026) **JA-ZB
==========================================================
1. Added validation for monthly cash plan consolidation same as annual cash plan consolidation
2. Changed the string of cash plan from remaining balance to actual balance in monthly cash plan
3. changed fetch from commitment method logic - Checks only commitments from vendor bills
4. Made annual cash plan monthly fields readonly when distribution method is not manual

18.0.0.30 (07-AUG-2026) **JA-ZB
==========================================================
1. New field in account groups to determine salary and allowances group 
2. Encumbrance creation logic from annual cash plan
3. Configurable past years incorporation in trend based distribution

18.0.0.31 (07-AUG-2026) **AM-ZB
==========================================================
1. Created a new model and view for cash limit adjustments 
2. Created separate menus for Tier 1 and Tier 2 cash limit adjustments 
3. Automated population of monthly cash plan and release plan based on month selection 
4. Added monetary fields for Original Balance, Adjustment Amount, Current Balance, and Monthly Planned Amount 

18.0.0.32 (10-AUG-2026) **AM-ZB
==========================================================
1. Added validation to ensure Cash Limit Adjustment increase requests do not exceed the available Unreleased Amount on the Cash Limit Release Plan.
2. Blocked retroactive adjustments: Added a constraint so users can only create Cash Limit Adjustments for the most recently approved Cash Limit Release Plan.
3. Blocked deletion of pending or approved Cash Limit Adjustments.

18.0.0.33 (10-AUG-2026) **JA-ZB
==========================================================
1. Cash limit adjustment constraints correction

18.0.0.34 (11-AUG-2026) **DB
==========================================================
1. Help String for computed fields

18.0.0.35 (11-AUG-2026) **DB
==========================================================
1. Cash limit release -t1 release amount computation
2. Cash limit release validation in payment

18.0.0.36 (12-AUG-2026) **DB
==========================================================
1. Cash Position Dashboard - Map based on Journals

18.0.0.37 (12-AUG-2026) **DB,JA-ZB,AM-ZB
==========================================================
1. Cash Position Dashboard - Change Filters code updated
2. Cash Limit Adjustment - Unreleased amount computation correction
3. Cash Limit Release - variance amount computation correctiion
4. Annual Cash Plan - Fetch from commitment- absolute value fetching
5. Monthly Cash Plan - Remaining amount computation correction

18.0.0.38 (12-AUG-2026) **JA-ZB
==========================================================
1. Salary and allowance commitment models created
2. Removed salary and allowance commitment creation from annual cash plan

18.0.0.39 (12-AUG-2026) **DB
==========================================================
1. Rename Journal to Bank and show the Bank Account Number in Journal list view

18.0.0.40 (13-AUG-2026) **DB
==========================================================
1. Bank Transfer - Cash Limit Release

18.0.0.41 (14-AUG-2026) **JA-ZB
==========================================================
1. Renamed salary commitment plan model to other.commitment
2. Created separated menus for salary and other commitments
3. Borrowing limit lines modifications

18.0.0.42 (14-AUG-2026) **JA-ZB
==========================================================
1. Resolved account access error by passing 'show_parent_account = True' in context
2. Updated the scheduler

18.0.0.43 (15-AUG-2026) **JA-ZB
==========================================================
1. Resolved account access error in Salary commitment creation by passing 'show_parent_account = True' in context

18.0.0.44 (15-AUG-2026) **JA-ZB
==========================================================
1. Added a boolean dield inside journal for Bank transer and set it as default for bank transfer operations

18.0.0.45 (15-AUG-2026) **JA-ZB
==========================================================
1. Added authorization documents in adjustment

18.0.0.46 (16-AUG-2026) **JA-ZB
==========================================================
1. Removed the other commitments menu from cash management

18.0.0.47 (18-AUG-2026) **JA-ZB
==========================================================
1. Added tier2 condition for annual revenue
2. Commented the Consolidated Revenue Forecaset and Monthly Consolidated Revenue Forecast

18.0.0.48 (18-AUG-2026) **JA-ZB
==========================================================
1. Added a new group for national treasury
2. Added authorization documents for all models

18.0.0.49 (19-AUG-2026) **DB/JA-ZB
==========================================================
1. fetch from commitment changes

18.0.0.50 (19-AUG-2026) **DB
==========================================================
1. fetch from schedules and validation changes

18.0.0.51 (19-AUG-2026) **DB
==========================================================
1. validation changes

18.0.0.52 20-AUG-2026 **DB/JA-ZB/AM-ZB
==========================================================
1. commitment changes

18.0.0.53 (20-AUG-2026) **DB
==========================================================
1. Show commitment amount in the monthly cash line only for debt and expenditure
2. Hide Segments for Debt Cash Plan(annual and monthly)
3. Quater Header in cash plan based on debt

18.0.0.54 (20-AUG-2026) **JA-ZB
==========================================================
1. T1 release amount calculation correction
2. Payment validation on request approval

18.0.0.55 (20-AUG-2026) **AM-ZB
==========================================================
1. Cash limit release correctiion
2. Cash release changes
3. fetch from commitment changes
4. adjustment changes


18.0.0.56 (28-AUG-2026) **DB
==========================================================
1. Rename disbursement schedule staging model

18.0.0.57 (07-SEP-2026) **AM-ZB
==========================================================
1. In the Other Expenditure Commitment category, the system is configured with 2 options for creating commitments based on the nature of the expenditure category: (1) pull budget data from the approved distribution, and (2) allow users to fill in manually (restricted by CoA).

18.0.0.58 (07-SEP-2026) **AM-ZB
==========================================================
1. other commitment XML view Fix 

18.0.0.59 (09-SEP-2026) **AM-ZB
==========================================================
1.Cash limit Release Sub allocation 
2.Make ACP distribution configuration organization-wise

18.0.0.60 (09-SEP-2026) **AM-ZB
==========================================================
1.Solved the Vendor Payment Validation Issue

18.0.0.61 (10-SEP-2026) **AM-ZB
==========================================================
1.Correct the Quarter Label alignment in lines ACP
2.When the annual cash plan is broken down into months, and its balance falls below the Approved Budget amount, the system should raise a validation 
3.Add budget chapter in ACP lines.

18.0.0.62 (15-SEP-2026) **AM-ZB
==========================================================
1.Fix Annual cash plan - View type account issue
2.Cash limit release carry forward calculation correctiion
3.Cash limit release - Projected Revenue(Projected Revenue Collection,Quarter Projected Revenue)
4.Added estimated revenue and expenditure figures to the Annual Cash Plan to display the variance.
5.Segment Domain Expansion for Revenue Tier 2:
   - Modified `_compute_segment1_domain` in `annual.cash.plan` to allow the selection of child organizations (Tier 3, Tier 4, etc.) on the Revenue side for Tier 2 plans.
   - Expenditure Tier 2 plans remain strictly limited to Tier 2 segments.

18.0.0.63 (15-SEP-2026) **AM-ZB
===========================================================
1.Added 'Continuous Period' validation constraint to Cash Limit Releases to enforce that the first release starts on the 1st day of the month and strictly prevents day gaps between consecutive releases.
2.Formatted all date fields in Cash Limit Release validation error messages to strictly display as DD/MM/YYYY.
3.Re-enabled the past-period block to restrict the creation and modification of cash limit releases to open, active periods, preventing retroactive entries.
4.Override the duplication action (`copy`) on cash limit releases to strictly prevent the creation of identical duplicate releases within the same period.
5.Added a validation constraint to enforce that new cash limit releases can only be created if their associated Fiscal Year is in the 'Open' state.

18.0.0.64 (16-SEP-2026) **AM-ZB
============================================================
1.Refactored Borrowing Limit to support Line-Level Multi-Currency transactions, allowing distinct currencies for individual limit lines.
2.Implemented dynamic base currency conversions across Borrowing Limit lines based on a customizable `exchange_rate_date`.
3.Enabled bi-directional currency computation on Borrowing Limit lines, allowing users to input limits directly in either the Base Currency or Foreign Currency.

18.0.0.65 (17-SEP-2026) **AM-ZB
============================================================
1.MCP: Display prior-year actual execution figures for the corresponding month as a comparative baseline.
2.Remove Duplicate Menu Cash Flow Forecaset

18.0.0.66 (21-SEP-2026) **AM-ZB
============================================================
1.Cash Release Period Configuration

18.0.0.67 (22-SEP-2026) **AM-ZB
==============================================================
1.Add Month wise period generation in cash Release Period Configuration
2.Fix View type account issue in MCP and consolidation
3.Add module icon

18.0.0.68 (22-SEP-2026) **AM-ZB
==============================================================
1.Migrated Commitment Control settings from global Settings to Organization-wise settings.
2.cash Release Period Configuration include target month period split

18.0.0.69 (25-SEP-2026) **AM-ZB
=================================================================================
1. Locked Monthly Cash Plan quarter balance fields by setting `store=True` and preventing recalculation once the plan reaches 'approved' states.
2. Add Annual Cash Plan "Prev Year Comparison" wizard to show previous approved and actual amounts 

18.0.0.70 (28-SEP-2026) **AM-ZB
=================================================================================
1.Made the Planned amount field editable in the Monthly Cash Plan lines and added a validation constraint to prevent the planned amount from exceeding the available Quarter Cash Plan Balance.
2.Migrated Expenditure Planning Methodology configuration from the Organization level (Analytic Account) to the Chart of Accounts (COA) level, enabling granular, line-by-line distribution strategies (Equal Distribution, Trend-Based, Commitment-Based) within a single Annual Cash Plan.
3.Added a 'Planning Method' column to the Annual Cash Plan lines (optional/hidden by default) that automatically populates from the COA when fetching the budget and can be manually overridden per line by the user.
4.Refactored the 'Fetch from Budget' action to completely drop and recreate all cash plan lines on each fetch to ensure a clean sync.

18.0.0.71 (28-SEP-2026) **AM-ZB
=================================================================================
1.Implemented a "Prev Year Comparison" wizard for the Monthly Cash Plan, matching the Annual Cash Plan functionality.

18.0.0.72 (29-SEP-2026) **AM-ZB
=================================================================================
1.Refactored Expenditure Planning Methodology to be configurable Economic Head-wise with Parent-to-Child inheritance.
2.Uncommitted PO Balance in Monthly Cash Plan.

18.0.0.73 (30-SEP-2026) **AM-ZB
==========================================================
1. Added a new consolidated "Estimated Revenue and Expenditure Variance" tab in the Annual Cash Plan that aggregates expected revenue and expenditure to show the net cash variance.
2. Made Organization segment columns and Month columns toggleable (optional) in both Annual and Monthly Cash Plans.
3. Enhanced the dynamic quarter grouping header to accurately auto-align above visible month columns, adapting seamlessly to user-hidden columns.
4. Implemented dynamic column header labels, displaying "Approved Revenue" and "Quarter Revenue Target" for revenue plans, and "Approved Budget" and "Quarter Plan Balance" for expenditure plans.
5. Restricted creation and modification of records from Many2one fields in Monthly Cash Plan.
6. Corrected tooltip for 'Uncommitted PO Balance' to clearly indicate it represents Pending Approval purchase orders.
7. Hide the 'Uncommitted PO Balance' column on Monthly Public Debt Cash Plans.

18.0.0.74 (30-SEP-2026) **AM-ZB
======================================================
1.Fix ACP Quarter label issue

18.0.0.75 (05-OCT-2026) **AM-ZB
=======================================================
1.Cash Limit release - Period Configuration Correction to exclude weekends

18.0.0.76 (08-OCT-2026) **AM-ZB
=======================================================
1.Add Source of Fund in the Cash Position report

18.0.0.77 (09-OCT-2026) **AM-ZB
=========================================================
1.Modify the ACP and MCP Previous Year Comparison View and also modify actual amount calculation
2.Drop old cash limit release model views and menus.

18.0.0.78 (12-Oct-2026) **AM-ZB
==========================================================
1. Refactored Tier 1 Cash Limit Release (`cash.release.t1`) ceiling logic to strictly align with the approved Monthly Consolidated Cash Plan (`monthly.consolidated.cash.plan`) across the entire portfolio (Tier 1 ministry operations plus subordinate Tier 2 departments).
2. Removed fallback to standalone Monthly Cash Plan (`monthly.cash.plan`) on Tier 1 releases, strictly requiring an approved Monthly Consolidated Cash Plan for expenditure releases.
3. Updated Tier 1 Cash Limit Release form view to display the Consolidated Cash Plan (`monthly_consolidated_cash_plan_id`) and removed `monthly_cash_plan_id` completely from the UI to prevent standalone MCP selection.
4. Updated the Cash Limit Release header stat button to display "Consolidated Plan" and navigate directly to the linked `monthly.consolidated.cash.plan`.

18.0.0.79 (16-Oct-2026) **AM-ZB
==========================================================
1. Annual Cash Plan: added the "Estimated Revenue & Expenditure" block (Estimated Revenue, Estimated Expenditure and Variance tiles). Revenue and expenditure are aggregated at the reporting level (the Tier 1 organisation, or the parent of a Tier 2 plan) including all organisations under it; Variance = Estimated Revenue - Estimated Expenditure.
2. Tier 2 plans also show the organisation's own share (Expected Revenue Budget and Expenditure Budget).
3. The block is hidden on debt plans.
4. Revenue plans: Fetch from Budget now sets the line planning method from the organisation's Revenue Planning Method instead of Manual; the plan's Planning Method is shown on the form header.
5. The line Planning Method column is read-only, and hidden on revenue and debt plans where one method applies to the whole plan.

18.0.0.80 (16-Oct-2026) **AM-ZB
============================================================
1.Added Sub Group (account_chapter_id, the account's chapter) on Monthly Cash Plan lines and Monthly Consolidated Cash Plan lines, computed as on Annual Cash Plan lines, and shown as an optional column before the Account.
2.Annual Cash Plan lines: added Q1-Q4 Total columns (sum of the three fiscal-year months of each quarter), shown after each quarter's months under the quarter header, with column totals.

18.0.0.81 (19-Oct-2026) **AM-ZB
============================================================
1. Cash release by bill type priority: T1 Cash Limit Release and T1 and T2 Allocation have a Bill Priority tab listing the outstanding vendor bills (approved or posted, not paid, due by the end of the period) of the organisations the release covers, one row per bill type in bill type priority order: Priority, Bill Type, Bills, Amount Due, Overdue, Cumulative Amount.

18.0.0.82 (20-Oct-2026) **TB-210053
==========================================================
1. Added audit log in the chatter for Annual Cash Plan line edits, and a notification to the approval history users when amounts are edited.
2. Added In-Transit amount in cash position dashboard

18.0.0.83 (22-Oct-2026) **AM-ZB
===============================================================
1.Monthly Consolidated Cash Plan lines: new Quarter Cash Plan Balance, carried from the source Monthly Cash Plan line on consolidation (Consolidate and Consolidate All Organisations). Shown as "Quarter Plan Balance" on expenditure and "Quarter Revenue Target" on revenue consolidations (optional columns, with totals).
2.Correct the Revenue cash plan menu names as per BSDD.

18.0.0.84 (23-Oct-2026) **AM-ZB
===================================================================
1.MCP - Introduce a field to show Budget Execution as of now.

18.0.0.85 (27-Oct-2026) **AM-ZB
===================================================================
1. Debt organisations (organisation flag Is Debt) are planned on the Public Debt Cash Plans only:
   - Tier 1 / Tier 2 Annual and Monthly Cash Plans no longer offer them as Organisation, and an Annual Cash Plan that is not a debt plan refuses one.
   - Fetch from Budget leaves out their distribution lines on non-debt plans.
   - Annual consolidation leaves out their plans and lines, and no longer expects a Tier II plan from them; Monthly consolidation leaves out their plans.
2. Annual Cash Plan lines: no negative amount for any period (FPDD "Validate no negative amounts for any period"). Saving a line with a negative month is refused, naming the months. Trend-Based distribution sets a month that would come out negative (refunds, negative growth rate) to 0.
3. Distribute Data: only after Fetch from Budget has run on the plan (lines added by hand are not enough; a revision needs its own fetch), and only for Equal Distribution or 		Trend-Based plans with lines, or COA-level plans with at least one Equal / Trend-Based line. Hidden for Manual, Commitment-Based and Auto-Populate.
   - Fetch from Commitment: only on expenditure plans with lines whose method is Commitment-Based or Auto-Populate, or COA-level plans with at least one Commitment-Based line.
   - Both still only in Draft; Fetch from Budget unchanged (Draft).

18.0.0.86 (28-Oct-2026) **AM-ZB
===================================================================
1.Annual Cash plan audit log in chatter

18.0.0.87 (28-Oct-2026) **AM-ZB
===================================================================
1. Cash Release Period Configuration: new Partial Week Handling option (Keep as separate period / Merge short partial weeks, default Merge) and Minimum Working Days per Period (default 3; 1-5 for weekly, 1-10 for bi-weekly).
   - On Generate Periods (weekly / bi-weekly), if the first period of a month has fewer working days than the threshold it is merged with the next period; if the last one is short it is merged with the previous period. Periods never cross the month end and are renumbered P1, P2...
   - Example (Monday start, Sat/Sun excluded, threshold 3): Nov 2026 P4 = 23-30 Nov (6 days); Oct 2026 P1 = 01-09 Oct (7 days).
2. Period lines show Working Days (excluding the selected weekend days) and a Merged Period flag.

18.0.0.88 (28-Oct-2026) **AM-ZB
===================================================================
1.Revenue Planning Method: Moved planning method configuration from Organisation to Account level, supporting Manual, Equal Distribution, and Trend-Based methods.
2.Group/Sub Group Configuration: Added planning method and trend years at Group and Sub Group levels, with priority-based fallback.
3.Trend-Based Planning: Added configurable historical years and conditional Growth Rate visibility when a plan contains Trend-Based lines.
4.Annual Cash Plan Columns: Revenue and expenditure segment columns are hidden by default and can be enabled through the column list.
5.Existing Plans: Existing planning methods are preserved. Use Fetch from Budget on draft plans to apply the new configurations.
6.Annual Cash Plan Comparison: Corrected Previous Budget and Current Approved Budget totals to avoid 12× duplication and fixed the Sub Group and Source of Fund column labels.
7.Monthly Cash Plan Comparison: Corrected Sub Group and Source of Fund column labels and made selected segment columns hidden by default.
8.Growth Rate Configuration: Moved Growth Rate settings to the Account, Sub Group, or Group level, separately for revenue and expenditure. Each Trend-Based line uses its account's configured growth rate.
9.Estimated Revenue & Expenditure: Restricted section visibility to organisations marked "Include in Technical Revenue Budget". Tier 1 plans display only Tier 1 figures, while Tier 2 figures appear on their respective plans. Removed the redundant "This Organization's Share" line from Tier 2 plans.

18.0.0.89(03-Nov-2026) **AM-ZB
==========================================================
1.Borrowing Limit must be positive and non-zero, both per line and in total (LAK).
2.At least one line with a valid amount is required.
3.Only open fiscal years are listed, and only the current fiscal year is allowed.
4.Selecting a past or future fiscal year displays "Not the current fiscal year" and clears the field.
5.Saving with a non-current fiscal year is prevented; existing records remain unaffected unless the fiscal year is changed.
6.Source of Fund (Segment 2) is mandatory for all borrowing limit lines.

18.0.0.90(05-Nov-2026) **AM-ZB
==========================================================
1. Restrict Expenditure Monthly Cash Plan creation to Month 2 and Month 3 of each quarter.
2. Automatically create Month 1 plans after approval of the quarterly Annual Cash Plan revision.
3. Prevent month selection until the first month's Annual Cash Plan revision is approved.
4. Allow system-generated plans to include Month 1.
5. Prevent negative values in Planned Amount, Annual Budget and Commitment Amount.
6. Restrict Annual and Monthly Cash Plan accounts to approved Budget Distribution accounts of the spending unit.
7. Improve Fetch from Annual Cash Plan to allocate the lower of the ACP amount and remaining quarterly balance.

18.0.0.91(09-Nov-2026) **AM-ZB
==========================================================
1. Actual Collection: Added a column showing approved revenue receipts for the plan month, matching revenue account and segments 1–10. 
2. Approval Snapshot: Actual Collection updates until approval. Once approved, the amount is frozen, including system-approved plans after deadlines.
3. Segment Columns: Hidden by default in Monthly Cash Plan lines; users can enable them through optional columns.
4. ACP UI: Budget Ceiling Type column hidden permanently from the list view (value retained).
5. Comparison View: Previous and Current Approved Budget totals moved to the header instead of repeating on every line.
6.For quarter-end MCPs (March, June, September, December), Planned Amount is automatically calculated as the remaining quarterly ACP balance after deducting the previous two months' planned amounts (minimum 0).

18.0.0.92(10-Nov-2026) **AM-ZB
============================================================================
1.Salary / Other Commitment Plan: only an open fiscal year can be selected. The Fiscal Year list shows only open years.
2.Salary Commitment Plans created automatically on Budget Distribution approval are not checked, so a distribution for a year that is not open yet can still be approved.
3.Other Expenditure Commitment, Manual estimation method (T04 FIN.P04.05): on Request Approval every line must have an amount greater than zero in every month of the fiscal year, and with Manual Entry the Commitment Amount must also be greater than zero. Otherwise the plan is not submitted and the message lists each account with the months still missing. Drafts can still be saved while being filled in.
4.Commitment Plan lines: Commitment Amount and the monthly amounts can no longer be negative ("Line '<account>': <month> cannot be negative.").
5.Salary & Allowance Cash Plan: only one plan per organisation, tier and fiscal year. Creating or changing a plan to a combination that already has one shows "A Salary & Allowance Cash Plan for <organisation> and fiscal year <year> already exists: <plan>. Delete it (if in Draft) or cancel it first to create a new one." Cancelled plans do not count.
6.Salary & Allowance Cash Plan, Fetch from Commitment: when no Salary Commitment (encumbrance) exists for any line of the plan, the message "Commitment Does Not Exist" 
7.Salary & Allowance Cash Plan: Fiscal Year defaults to the current fiscal year.
8.Salary & Allowance Cash Plan lines: Approved Budget and the monthly amounts must be positive ("Line '<account>': <month> must be a positive amount.").
9.Salary & Allowance Cash Plan: Authorization Documents added (auth.document.mixin), with an "Authorization Documents" tab on the form.

18.0.0.93(10-Nov-2026) **AM-ZB
============================================================================
1.Consolidated Cash Plan: Authorization Documents added (auth.document.mixin), with an "Authorization Documents" tab on the form. Fixes the error on Request Approval: "'consolidated.cash.plan' object has no attribute 'action_check_required_documents'".
2.Monthly Cash Plan lines: columns rearranged so the quarter figure comes right after the annual one and before the month's Planned Amount. Revenue: Annual Revenue, Quarter Revenue Target, Actual Collection, Planned Amount. Expenditure: Annual Budget, Quarter Plan Balance, Planned Amount. Debt: Annual Budget, Quarter Debt Plan Balance, Planned Amount.
3.Revenue Monthly Cash Plan, Actual Collection: now cumulative from the start of the fiscal year up to the end of the plan's month (e.g. a February plan shows January + February collections). Plans approved before this change keep the month-only figure frozen at their approval.

18.0.0.94(11-Nov-2026) **AM-ZB
============================================================================
1.Correct T05 menu and action names and rearranged fields

18.0.0.95 (11-Nov-2026) **TB-210053
==========================================================
1. Added notification when AEP tier 2 is not created while consolidating.
2. Updated the planned amount limit constraints.

18.0.0.96(16-Nov-2026) **AM-ZB
==========================================================
1.Fix Incorrect Quarterly Cash Plan Calculation During Expenditure ACP Consolidation
2.Salary Commitment Revision: Upon approval of a revised T1 Budget Distribution, retain closed-period commitments and encumbrances, and recalculate open periods based on the revised budget. Refresh and auto-approve draft commitments, notify pending approvals, and set commitments to zero for removed organisations. Log period details in chatter and server logs.
3.Salary & Allowance Cash Plan: Display current, closed, and remaining open periods. Fetch from Commitment must preserve existing closed-period values and log period counts in chatter.

18.0.0.97 (17-Nov-2026) **TB-210053
==========================================================
1. Changed the domain of revenue organization based on revenue tier type
2. Renamed the approved budgets from revenue parts
3. Added notification when AEP tier 2 is not created while consolidating in monthly.
4. Added validation if MCP set greater than ACP.

18.0.0.98 (18-Nov-2026) **TB-210053
==========================================================
1. Revenue Tier 1 plans now fetch their own lines from the parents Budget Distribution when the organisation has none of its own.

18.0.0.99 (18-Nov-2026) **AM-ZB
==========================================================
1.add trend-based other commitment estimation,Add configurable trend years, historical expenditure analysis, monthly distribution.

18.0.0.100 (19-Nov-2026) **AM-ZB
=========================================================
1.Added Q1–Q4 quarterly totals to T1 and National ACP Consolidation lines.
2.Updated consolidation to skip Draft ACP records; only Pending Approval records block consolidation.
3.Added MCP account validation against corresponding ACP lines and T1/T2 Budget Distribution.

18.0.0.101 (20-Nov-2026) **TB-210053
==========================================================
1. Revenue tier plan fetch issue fix

18.0.0.102 (21-Nov-2026) **TB-210053
==========================================================
1. Revenue tier 1 child+exact fetch added 

18.0.0.103 (23-Nov-2026) **AM-ZB
=========================================================
1.Add authorisation document in salary and allowance commitment

18.0.0.104 (24-Nov-2026) **AM-ZB
=========================================================
1. Equal Distribution: Salary & Allowance Commitment Planning now always uses Equal Distribution for all organisations.
2. Organisation Settings: Equal Distribution is set as the default and the planning method is read-only.
3. Encumbrance Reference: Added a unique reference per spending unit (`Plan/Spending Unit Code`), shared across all months.
4. Balance Validation: Submission and approval are restricted until the Remaining balance of every line is zero. Error messages show remaining, estimated and distributed amounts.
5. Quarterly Totals: Added Q1–Q4 Total columns with column totals. Remaining is visible by default.
6. Header Alignment: Fixed quarterly header alignment based on the dynamically displayed columns.

18.0.0.105 (24-Nov-2026) **TB-210053
==========================================================
1. Change the readonly condition from commitment planning method 

18.0.0.106 (25-Nov-2026) **AM-ZB
==========================================================
1.Salary Commitment Plan: the submit check (state -> Pending Approval / Approved) now computes each line's Remaining from its 12 months (estimate - distributed) instead of the stored budget_remaining, which could be stale, and refuses a plan without lines. Every line must be fully distributed (Remaining 0) before submission.

18.0.0.107 (25-Nov-2026) **AM-ZB
==========================================================
1.Added a unique reference per salary commitmennt.

18.0.0.108 (25-Nov-2026) **AM-ZB
==========================================================
1. Budget Distribution Revision: Closed months (up to the current month or containing a posted salary bill) remain unchanged. Only open months are recalculated based on the revised budget. Closed months are listed in chatter when non-consecutive.
2. Sub Group Column: Added a read-only, stored Sub Group column after Account, populated from the account's account_chapter_id, including existing records during upgrade.

18.0.0.109 (26-Nov-2026) **TB-210053
==========================================================
1. Change the search condition in salary bill search 

18.0.0.110 (27-Nov-2026) **AM-ZB
======================================================================
1.Enable parent account access during system-generated commitment creation.
2.Add an Other Expenditure flag to COA, Account Group and Sub Group, excluding Salary & Allowance accounts.
3.Automatically create, distribute and approve Other Expenditure commitment plans with monthly commitments for all flagged accounts.
4.Sync system-generated Other Expenditure plans during Budget Distribution revisions, preserving existing user-created plans.
5.Hide Account Group and Account fields in system-created Commitment Plans.
6.Fix Monthly Cash Plan quarterly balance calculation.

18.0.0.111 (30-Nov-2026) **AM-ZB
======================================================================
1.System-approved MCPs (first month of each quarter) bypass all tier reviews, with no approval banner or reviewer to-do.

18.0.0.112 (01-Dec-2026) **AM-ZB
=============================================================
1.Annual Expenditure Plan: Excluded salary-related expenditure lines from ACP.
2.Hierarchy-Based Expenditure Planning: Introduced flexible planning methods at Organisation, Chapter, and COA levels, allowing different methods for individual expenditure lines within the same ACP.
3.Debt Auto-Population: Validated debt data auto-population to ensure the retrieved data is accurate and as expected.

18.0.0.113 (02-Dec-2026) **AM-ZB
=============================================================
1.Borrowing Limit: Added an Allow Other Fiscal Year checkbox to permit entering borrowing limits for future or other fiscal years.
2.Salary & Allowance Cash Plan: Fetch from Budget now clears existing lines and recreates them from the approved Budget Distribution. Chatter logs the cleared and created line counts.
3.National Consolidation (Annual & Monthly): Included Public Debt and Tier 1/Tier 2 plans in national consolidation. Ministry-level consolidation continues to exclude Public Debt.
4.Tresury operations Menu Rearrangement 
5.Add below threshold balance in MCP

18.0.0.114 (02-Dec-2026) **TB-210053
==========================================================
1. Added support function for threshold limit fetch

18.0.0.115 (03-Dec-2026) **TB-210053
==========================================================
1.Allowed zero-month configurations in ACP, Annual Revenue Forecast (ARF), and Debt Planning.
2.Excluded the Customs Department of the Ministry of Finance (MOF) from T1 revenue fetching.
3.Renamed the Public Debt Planning method from Auto-Populate to Commitment-Based.

18.0.0.116 (03-Dec-2026) **TB-210053
==========================================================
1. Enabled full field editing for Debt Annual Cash Plan lines, including segments, accounts, planning methods, and monthly allocations, while retaining calculated-field readonly restrictions and month-lock validations.

18.0.0.117 (06-Dec-2026) **AM-ZB
===========================================================
1.Revenue MCP: Hide Budget Executed column.
2.Rename Actual Collection to Actual Collection to Date.
3.Add computed Remaining Collection column with total.
4.Retain approval-time Actual Collection for approved plans.
5.Hide collection columns for Public Debt and Grant plans.
6.Borrowing Limit: Make Program Segment optional.
7.Rename Borrowing Limit (Foreign Currency) to Borrowing Limit.

18.0.0.118 (06-Dec-2026) **AM-ZB
===========================================================
1.Consolidated Cash Plan Revision: Fixed duplicate validation by checking active plans only. Applied to Consolidated and National Consolidated Cash Plans. 
2.Monthly Cash Plan Validation: Standardised warning title to "Validation Error" and simplified the 1st-month restriction message.
3.Consolidated Cash Plan Submission: Added automatic reconsolidation before submission to refresh lines and source plans from the latest approved Annual Cash Plans, with improved Tier II missing-plan validation.

18.0.0.119 (07-Dec-2026) **AM-ZB
===================================================================
1.T1 Cash Release – Revenue: Added national monthly revenue target, actual revenue collected, total revenue collected and total cash released. Added warning when cash released exceeds revenue collected.
2.T1 Cash Release – Validation: Prevented submission when total cash released exceeds total revenue collected. Updated the zero-release amount validation message.
3.T1 Cash Release – Carryforward: Revised carryforward calculation to consider only the previous release's unallocated balance, preventing double counting.
4.T1 Cash Release – Availability: Updated Not Yet Distributed and Sub Allocation capacity calculations to include carryforward.
5.Sub Allocation: Prevented selection of previous releases whose remaining balance has been carried forward to a subsequent release.
6.T1 Cash Release – Monthly Consolidated Plan: Updated labels, help texts, smart button and validation messages to reference the Monthly Consolidated Cash Plan.
7.T1 Cash Release – List View: Added Period column and made selected financial columns optional, hidden by default.
8.T1/T2 Sub Allocation Lines: Reordered Current Allocation and updated column visibility.
9.Bills by Priority: Updated bill columns, corrected Total and Amount Due currency values, highlighted overdue bills in red and improved sorting.
10.Bills Search View: Added Overdue, Partially Paid, Bill Date and Due Date filters, with grouping by Bill Type, Organisation, Vendor and Due Date.
11.Journal: new checkbox Include in Cash Position (form, shown on bank journals, after Bank Transfer; optional column in the journal list). Only bank journals with it ticked are shown on the Cash Position dashboard

18.0.0.120 (08-Dec-2026) **AM-ZB
===================================================================
1.Cash release carry forward calculation fix