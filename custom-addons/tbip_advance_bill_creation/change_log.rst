
18.0.0.1 (02-JUN-2026) **SR-ZB
==========================================================
New Module For Advance Bill Creation


18.0.0.2 (02-JUN-2026) **SR-ZB
==========================================================
Validation ,fields arrange
configuration of advance product section inside impact pro

18.0.0.3 (04-JUN-2026) **SR-ZB
==========================================================
Restrictions With Bill Type,Advnace Category

18.0.0.4 (05-JUN-2026) **SR-ZB
==========================================================
Bank Details

18.0.0.5 (05-JUN-2026) **SR-ZB
==========================================================
Validation

18.0.0.6 (22-JUN-2026) **SR-ZB
==========================================================
Advance bill creation logic change.

18.0.0.7 (01-JUl-2026) **SR-ZB
==========================================================
List only the advance product for advance category,advance percentage not required true for po.

18.0.0.8 (08-JUl-2026) **SR-ZB
==========================================================
Recoupment Logic change and retention bill for contract.

18.0.0.9 (10-JUl-2026) **SR-ZB
==========================================================
Contract Period for Contract and milestone date has to be between contract period.

18.0.0.10 (16-JUl-2026) **SR-ZB
==========================================================
Field name change for amount % .

18.0.0.11 (22-JUl-2026) **SB
==========================================================
1. Added new onchange method for start_date and end_date

18.0.0.12 (23-JUl-2026) **SB-ZB
==========================================================
Remove Purchase from payment.

18.0.0.13 (25-JUl-2026) **SB-ZB
==========================================================
Budget Balance Calculation change.

18.0.0.14 (26-JUl-2026) **GP-ZB
==========================================================
Added allowed ministries and amximum amount field in advance categories and changed the constrain based on that amount,count.

18.0.0.16 (26-JUl-2026) **GP-ZB
==========================================================
previou manifest  version was 14 not 15 
Analtic didtribution fetch in bill from po.

18.0.0.17 (30-JUl-2026) **GP-ZB
==========================================================
Budget Balance Amount currency convertion.

18.0.0.18 (04-AUG-2026) **SB
==========================================================
1. Added new field in class PurchasePaymentMilestone
2. Introduced new method to create multi-year based encumbrance on PO approval

18.0.0.19 (04-AUG-2026) **GP-ZB
==========================================================
Fixed an error in budget balance showing functionality in account move line.

18.0.0.20 (14-AUG-2026) **SB
==========================================================
1. Added new fields in PurchasePaymentMilestone
2. Added Allocated Budget Fetching functionality to Milestone Lines
3. Added Validation method according to the fetched budget and sum of milestone amount where lines come under the same period
4. Updated Analytic item creation method
5. Updated PO form view

18.0.0.21 (10-SEP-2026) **SB
==========================================================
1. Added new field in class PurchasePaymentMilestone and AccountMoveLine to manage completion certificate 
2.Updated Bill Form View

18.0.0.22 (23-OCT-2026) **SB
==========================================================
1. Addded _check_milestone_balance() in AccountMove classs to handle milestone balance validation
2. Commented button_confirm() in PurchaseOrder class to move milestone validation to approval request
3. Updated _create_analytic_lines() to manage creation and reversal of analytic items regarding tax values
4. Added new validation methods in class PurchasePaymentMilestone, also updated amount computation based on orderline
5. Introduced move_line_id in class AuthDocumentRecord 
6. Updated corresponding views

18.0.0.23 (27-OCT-2026) **SB
==========================================================
1. Updated _check_recoupment_rate() and added _check_is_milestone_achievement()  in class PurchaseOrder
2. Added new boolean field is_milestone_achieved in class PurchasePaymentMilestone

18.0.0.24 (28-OCT-2026) **SB
==========================================================
1. Added new fields enable_bill_tax_control, bill_tax_product_id, bill_tax_liability_account_id in 
class ResConfigSettings and ResCompany
2. Added new field bill_tax in class ProductTemplate
3. Updated AccountMove for implement Tax vouchers for bills
4. Added new field is_bill_tax_line in AccountMoveLine
5. Updated corresponding views

18.0.0.25 (08-NOV-2026) **SB
==========================================================
1. Updated manifest depends

18.0.0.26 (09-NOV-2026) **SB
==========================================================
1. Updated class PurchasePaymentMilestone and PurchaseOrder to fix currency conversion issue

18.0.0.27 (13-NOV-2026) **SB
==========================================================
1. Updated AccountMove and AccountMoveLine for implementing Tax Deduduction and Accounting Entries
2. Inherited AccountTax class to add a new field
3. Updated corresponding views

18.0.0.28 (15-NOV-2026) **SB
==========================================================
1. Updated Tax deduction functionality
2. Added new class BillClaimtype
3. Updated corresponding views

18.0.0.29 (16-NOV-2026) **SB
==========================================================
1. Updated budget checking with org hierarchy and budget statement

18.0.0.30 (16-NOV-2026) **SB
==========================================================
1. Fixed issue on upgrading module

18.0.0.31 (16-NOV-2026) **SB
==========================================================
1. Updated _check_budget_balance() to fix upgrade issue

18.0.0.32 (17-NOV-2026) **TB-13430
==========================================================
1. Contract revision: bills move to the new milestones; a milestone cannot go below its billed amount.
2. The revised contract commits only the unbilled amount.

18.0.0.33 (18-NOV-2026) **SB
==========================================================
1. Updated PurchaseOrder class to fix commitment creation methods

18.0.0.34 (24-NOV-2026) **SB
==========================================================
1. Updated payment_milestone_ids attributes with copy=True

18.0.0.35 (09-DEC-2026) **SB
==========================================================
1. Added new methods _sync_header_segments_from_po_lines(),_fetch_po_lines class() 
   and updated _onchange_milestone_id() in class AccountMove 
2. Updated corresponding views   
