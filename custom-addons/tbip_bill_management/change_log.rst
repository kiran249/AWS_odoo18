
18.0.0.1 (05-JUN-2026) **SR-ZB
==========================================================
New Module For Bill mangement.

18.0.0.2 (11-JUN-2026) **SR-ZB
==========================================================
Off budget,Disaster recovery Bill.

18.0.0.3(19-JUN-2026) **SR-ZB
==========================================================
visibility and required condition of custome bill fields according to the bill type.
domain for contract_id .

18.0.0.4(22-JUN-2026) **SR-ZB
==========================================================
Bill type visibility change.

18.0.0.5(01-JUl-2026) **SR-ZB
==========================================================
Technical revenue bill,domain for contract_id.

18.0.0.6(08-JUl-2026) **SR-ZB
==========================================================
In bill make field partner,date,organization,billtype Required Ture.
Retention bill function.

18.0.0.7(13-JUl-2026) **SR-ZB
==========================================================
Remove partner Required from journal entry.

18.0.0.8(15-JUl-2026) **SR-ZB
==========================================================
Customer Refund process.

18.0.0.9(15-JUl-2026) **SR-ZB
==========================================================
Contingent Liability Bill Creation and central bank boolean.

18.0.0.10(16-JUl-2026) **SR-ZB
==========================================================
Demo product and budget cash plan check exclude for disaster relief bill.

18.0.0.11(18-JUl-2026) **SR-ZB
==========================================================
In disaster recovery bill  need to check budget only while confirm only, not in  requesting.

18.0.0.12(20-JUl-2026) **SR-ZB
==========================================================
Off budget bill project domain.

18.0.0.13(23-JUl-2026) **SR-ZB
==========================================================
Smart Cash boolean in journal.


18.0.0.14(23-JUl-2026) **GP-ZB
==========================================================
Future date constrain has been removed.

18.0.0.15(26-JUl-2026) **GP-SR-ZB
==================================================
1.encumbrince Reversal
2.for contractor beneficiary ne need of showing bill type salary,pension.
3.a field named claim type with advance and null option

18.0.0.16(26-JUl-2026) **GP-SR-ZB
==================================================
Debt note in bills in draft state.

18.0.0.17(27-JUl-2026) **SR-ZB
==================================================
1.bill type pension then benficiary only and vise versa.
2.pension product with boolean is_pension.
3.only one posted bill for a beneficiary of type pension bill.
4.employee to vendor connect .

18.0.0.18(27-JUl-2026) **SR-ZB
==================================================
demo product for salary bill creation.

18.0.0.19(28-JUl-2026) **SR-ZB
==================================================
Refund , Off Budget Changes .

18.0.0.20(30-JUl-2026) **SR-ZB
==================================================
Contigent bill creation from govern guarentee.

18.0.0.21(30-JUl-2026) **SR-ZB
==================================================
Techical Revenue Bill Creation.

18.0.0.22(30-JUl-2026) **SR-ZB
==================================================
Check Revenue Line Constrain fix .

18.0.0.23(07-AUG-2026) **SR-ZB
==================================================
Encumbrance for salary bill.

18.0.0.24(10-AUG-2026) **SR-ZB
==================================================
Encumbrance for salary bill change in reversal logic.

18.0.0.25(11-AUG-2026) **SR-ZB
==================================================
Footer visibility issue in vendor bill fixed.

18.0.0.26(12-AUG-2026) **SR-ZB
==================================================
Encumbrance for salary bill change in reversal logic change.

18.0.0.27(13-AUG-2026) **SR-ZB
==================================================
Government Guarantee changes.

18.0.0.28(14-AUG-2026) **JA-ZB
=================================================
Other commitment encumbrance reversal.

18.0.0.29(18-AUG-2026) **SR-ZB
=================================================
Domain excluding lending agency.

18.0.0.30(22-SEP-2026) **AK-ZB
=================================================
Organisation and other segment values not populated from Original Bill in Debit Note.

18.0.0.31(29-SEP-2026) **SR-ZB
=================================================
PSU/Government Agency many2one in guarantee.

18.0.0.32(29-SEP-2026) **SR-ZB
=================================================
Guarantee bill issue fix.

18.0.0.33(08-OCT-2026) **SB
=================================================
1. Added new field 'technical_revenue_remaining' in bill lines and added corresponding computed field
2. Added new fields(segment5, fiscal_year_id) in OrganizationAccountMapping class
3. Updated _compute_total_revenue().

18.0.0.34(23-OCT-2026) **SB
=================================================
1. Updated _compute_total_revenue and _compute_utilized_amount() to fix segment  mismatch

18.0.0.35(27-OCT-2026) **SB
=================================================
1. Added new fields revenue_percentage, allowed_revenue and corresponding compute method in OrganizationAccountMapping
2. Updated _compute_technical_revenue_amount in AccountMove
3. Updated Corresponding views

18.0.0.36(28-OCT-2026) **SR-ZB
=================================================
File upload size and text limit added for guarantee.

18.0.0.37(28-OCT-2026) **SR-ZB
=================================================
Error fix.

18.0.0.38(28-OCT-2026) **SR-ZB
=================================================
Paid amount calculation fix in guarantee.

18.0.0.39(30-OCT-2026) **AK-ZB
=================================================
1. Guarantee: Interest Rate must be greater than zero.
2. Guarantee: Loan Duration must be greater than zero.
3. Guarantee: Loan Amount must be greater than zero.
4. Guarantee: Guarantee Date must be the current date.
5. Guarantee: Guarantee Type made required in form view.

18.0.0.40(03-NOV-2026) **SR-ZB
=================================================
1)File type restriction in file upload in guarantee registration.
2)SOE repay invoice creation for guarantee bill.

18.0.0.41(08-NOV-2026) **TB-13430
=================================================
1. Added budget line selection per vendor bill line (after Product), filtered by fiscal year of the bill date and
   organisation, including child units, regardless of balance; sets the line's account and analytic distribution.
2. Picked line keeps its analytic distribution on header segment changes; resets (account and analytic) on product
   change or clearing. Changing the bill organisation or date clears picks that no longer match, with a warning.
3. Restricted budget line selection to draft vendor bills without a linked contract milestone.
4. Pop-up rows with zero / negative balance and bill-line Budget Balance below the line amount shown in red.

18.0.0.42 (18-NOV-2026) **TB-13430
==========================================================
1. Outstanding payments on a bill show only the bill's organisation and skip entries the user cannot open (fixes Access Error).

18.0.0.43(20-Nov-2026) **SB
=================================================
1. Updated AccountMove views

18.0.0.44(02-DEC-2026) **SR-ZB
=================================================
Translate true for justification and remark field in guarantee.

18.0.0.45(09-DEC-2026) **SB
=================================================
1. Updated milestone_id visibility condition in AccountMove views
