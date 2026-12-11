18.0.0.1 (23-JUL-2025) **SR-ZB
==========================================================
New module for Payment Order.

18.0.0.2 (11-August-2026) **TB-260004
==========================================================
1. ImpactPRO Payment Request module is merged into payment processing.
2. Menus, screens associated to payment request is merged here.
3. Added fetching method for payement request into order.
4. New buttons introduces for validations, bank status fetching etc.
5. New fields were added in order model.
6. Inherited and extended payment allocation based in bill selected in payment model.

18.0.0.3 (18-August-2026) **TB-260004
==========================================================
1. Modified fetch method in payment order model.
2. Delivery Note qweb-pdf report was implemented to build a dynamic pdf report for payment orders.
3. Added an active field in account move and web ribbon for archival.
4. Updated key (self_processing) in slection field treasury type.
5. Removed payment mode selection field and introduced relational payment_mode field.
6. Defined methods for cecking weekly cash release plan.
7. View based changes like button visibilty modification, field attribute adjustment etc.

18.0.0.4 (19-August-2026) **TB-260004
==========================================================
1. Modified weekly cash release limit checking method.
2. New field for payment_category.
3. Modified fetch method in payment order model and unlink method to update payment_category field.
4. Uncommented sub_status model from init file in model.py file.

18.0.0.5 (20-August-2026) **AK-ZB
==========================================================
1. Implemented Payment Reversal (Sub-process I: reversal after GL posting) using standard vendor credit notes.
2. New fields is_payment_reversal and reversal_bill_id added in account move model to flag and trace reversal paid vendor bill.
3. New field remaining_qty_to_reverse added in account move line model to track quantity still available for reversal per line.
4. Added onchange on reversal_bill_id to auto-fill partner, dates, payment terms, bank, segments and bill lines, pre-filling remaining quantities.
5. Restricted creation of payment reversal entries to the new Payment Reversal Initiator User group.
6. New stat button, Bill To Reverse field and Reversal Date label added on the Payment Reversal form.
7. New Payment Reversals menu and list/form action added under Accounting > Vendors.

18.0.0.6 (01-September-2026) **AK-ZB
==========================================================
1. Added Payment Reversal for unpaid bills (before payment release), along with the existing reversal for paid bills.
2. New field reversal_stage lets the user pick Paid Bill or Unpaid Bill; the bill selection field updates automatically based on this choice.
3. Bill to Reverse now also accepts posted bills that are not yet paid, not just paid or partially paid ones.
4. Payment Reversal button now opens the existing reversal record(s) for the bill instead of always creating a new blank one. Fixed a broken view link found in this area.
5. Payment Reversal button is now hidden until at least one reversal exists for the bill.
6. Added Bill Amount, Already Reversed and Amount to Reverse Balance fields to show how much of a bill can still be reversed.
7. Added a check that blocks saving a reversal if its amount is more than what is left to reverse on the bill.
8. Updated the Payment Reversal form, menu and README to match the above changes.

18.0.0.7 (08-September-2026) **TB-260004
==========================================================
1. New sub status fields and its record creation data were added.
2. Unique Sequence no created while saving payment record.
3. Payment request views got updated with new fields.
4. Payment requet fetching method updated accoding to new fields added and also to prevent the creation of duplicate payment request lines.
5. New constraint method for prevent the creation of duplicate payment request lines while saving.

18.0.0.8 (09-September-2026) **TB-260004
==========================================================
1. Updated payment request fetch method to change accordingly when any of the lines in payment order line got rejected.

18.0.0.9 (16-September-2026) **TB-260004
==========================================================
1. Commented a validation code.

18.0.0.10 (16-September-2026) **TB-260004
==========================================================
1. Updated payment request fetch method to change accordingly when any of the lines in payment order line got rejected.
2 Updated payment_status field in payment.order.line and same field is added with its associated account.payment model and also on both views.
3. Added a new feature to cancel and send notification when a payment is rejected from bank.
4. Temporarily added a new wizard for downloding and uploading excel sheets to update bank payment status since we dont have finlink integration.
5. If bank pays, the payment will be updated with bank payment status and confirm(action_post) will be called. If rejection happends, payment 
   should be canceled via the buttons added for cancelling.

18.0.0.11 (18-September-2026) **TB-260004
==========================================================
1. Moved bank balance checking method to this module.
2. Updated voucher_no, journal related methods, etc.
3. Updated cancellation, On hold payment bank status and sending notification to the stakeholders as well as creating todo tasks there
   with cancellation tag.

18.0.0.12 (21-September-2026) **TB-260004
==========================================================
1. New qweb-based pdf report is implemented.
2. Default due amount in payment model.
3. Uncommented the constraint method for blocking the outbound payments with higher values than due.
4. Updated fetch method in payment order to support on-hold methods also to be appeared on one or more orders.
5. Constraint validation to prevent payment request duplication.
6. Delivery note creation notebook page and button got commented.

18.0.0.13 (25-September-2026) **AK-ZB
==========================================================
1. Payment Reversal now starts from the Payment Order and Payment Request (reversal_order_id, reversal_payment_request_id); the bill and its lines are fetched from the selected request.
2. Payment Order selection limited to approved orders ready to process; Payment Requests are scoped to the selected order.
3. After-GL reversals list paid Payment Requests; before-GL reversals list rejected Payment Requests that are not paid or cancelled.
4. Reversible balance now uses the amount actually settled in cash instead of payment state.
5. Payment Request and Step Catalogue details shown in a new 'Payment Details' section: Spending Unit, Bill Serial, Payment Date, Reference, Amount, Expenditure Period, Gross, Tax and Net amounts.
6. Partial reversal supported through reversal_amount and Apply Amount, with pro-rata bill line allocation; Reversal Amount defaults from the selected Payment Request.
7. Dedicated Payment Reversal sequence added, generated when the reversal is saved.
8. Reversal fields moved into dedicated form sections without affecting the base header layout; duplicate-document warning banner hidden on reversals.
9. Payment Reversal Post access restricted to the Confirm / Post group.
10. Reversal columns and filters added to the standard Bill list and search views through view inheritance.
11. Payment Reversals smart buttons added on Payment Request and Vendor Bill (read-only); new reversals are created from the Payment Reversals menu.
12. Before-GL reversal posting releases the budget/cash plan encumbrance and cancels the rejected Payment Request so a new payment can be raised.
13. Posting a reversal notifies Spending Unit users, Initiator/Approver groups and the responsible Treasury users (based on bill access) through popup, bill/request chatter and Discuss Inbox, without sending emails.
14. Redundant reversal_payment_order_id computed field and related view columns removed.
15. Vendor Bill and Credit Note payment status extended with Reversed, Partial Reversed, Paid & Recover and Partial & Recover; Paid & Recover is set only when the bill is settled by the reversal alone.
16. Pay button and outstanding debit/credit hints remain available for Partial Reversed and Partial & Recover bills with a remaining balance.

18.0.0.14 (25-September-2026) **TB-260004
==========================================================
1. sub_status default creation with no update as 1.
2. payment order details added in request.
3. Journal string and action post visibility modification.
4.Fetch method domain management.

18.0.0.15 (25-September-2026) **TB-260004
==========================================================
1. Removed some Translations

18.0.0.16 (27-September-2026) **TB-260004
==========================================================
1. Added button visibility for bank payment status, confirm button of payment.

18.0.0.17 (28-September-2026) **AK-ZB
==========================================================
. Payment Order domain on payment reversal restricted to orders having paid payment request lines.
2. Segements on Debit notes Readonly
3. Bill Reference made readonly on payment reversal entries.

18.0.0.18 (28-September-2026) **AK-ZB
==========================================================
1. product in Debit Note Lines made editable

18.0.0.19 (30-September-2026) **SR-ZB
==========================================================
1. Company field in Payment order

18.0.0.20 (14-OCT-2026) **SR-ZB
==========================================================
Smart cash boolean for payment order


18.0.0.21 (26-OCT-2026) **AK-ZB
==========================================================
1. Debit Note now shows "Draft Debit Note" instead of "Draft Vendor Credit Note" in the title.
2. Chatter now logs "Debit Note Created" instead of "Refund Created".
3. Payment reversal notification now goes only to the bill and payment request creators and the users who reviewed the Debit Note, not to whole groups.
4. Debit Note: Cancel now asks for a reason, which is saved on the Debit Note and shown in the chatter.

18.0.0.22 (27-OCT-2026) **AK-ZB
==========================================================
1. A posted Debit Note can now be settled directly with the standard Pay button when the vendor pays it back.
2. The receipt uses the Debit Note's segments, its reference as memo, the Manual method, and the journal and Payment Mode of the original payment.
3. Paying a Debit Note shows a warning, asks for confirmation and requires a justification, which is saved on the payment.
4. On Debit Note payment, the journal, payment method, memo and difference handling are locked, and the amount cannot be more than the Debit Note balance.

18.0.0.23 (28-OCT-2026) **TB-260004
==========================================================
1. Conditional validation added to ensure the invisibility of Payment mode cash when bill type os vendor_bill or payroll.
2. UI modification done in payment order form page to include journal bank balance naand weekly cash release amounts.
3. Methods to showcase whether a payment order is eligible for sending to bank after calculating the available balance in weekly cash release.

18.0.0.24 (04-NOV-2026) **TB-260004
==========================================================
1. Methods and fields for supporting SoF validations for Earmarked/EBF and Consolidated funds.

18.0.0.25 (05-NOV-2026) **TB-260004
==========================================================
1. Corrected the validations for earmarked, ebf and consolidated funds.

18.0.0.26 (17-NOV-2026) **TB-260004
==========================================================
1. New fields and methods supporting fetching of payment-ready bills and creation of payment request records automatically.
2. Defined Tuning methods for adjusting behaviours of payment order fields such as payment mode.
3. Defined helper methods associated with first point.
4. Unlink method of order.line got modified.
5. Payment release type also introduced in payment order since request screen is no more usable.

18.0.0.27 (18-NOV-2026) **TB-260004
==========================================================
1. Payment mode in payment order modified.
2. Fetching Bills method modified to support held payments.
3. Cancel and return method modified to set substatus of bills as rejected when bank rejects a payment.

18.0.0.28 (20-NOV-2026) **AK-ZB
==========================================================
1. Payment Reversal: Payment Request is no longer selected by the user; the field is hidden and the bill's latest in-process/paid Payment Request is linked automatically in the background.
2. New "Bill To Reverse"  selection added, limited to the paid bills of the selected Payment Order and the selected vendor.
3. Reversal details (lines, partner, reference, segments, amounts) are now fetched from the selected bill instead of the Payment Request.
4. Payment Date on the reversal is taken from the Payment Order date.
5. Changing the Payment Order or reversal type clears the selected bill, Payment Request, lines and reversal amount.

18.0.0.29 (20-NOV-2026) **TB-260004
==========================================================
1. Payment Order field modifications including force_save,appearance change etc.
2. Calulation of balance fields modified to support the ongoing order's total_amount also.
3. Removed duplicate codes from payment model.

18.0.0.30 (27-NOV-2026) **AK-ZB
==========================================================
1. T2068 Automatic Debit Note Reversal at End of Financial Year: new yearly scheduled action settles every posted Debit Note (payment reversal vendor credit note) that still has an open balance, on the last day of the financial year (31 December).
2. Settlement goes through the standard Register Payment wizard dated on the year-end date, so the existing Pay button rules (journal / payment mode of the original payment, amount cap, justification) still apply.
3. New model debit.note.year.end.log (Debit Note Year-End Settlement History) records one row per Debit Note per run with Payment Date, Status (Done / Failed) and failure Reason.
4. Each Debit Note is processed in its own savepoint: a failure is rolled back, logged as Failed, and the run continues with the next Debit Note.

18.0.0.31 (30-NOV-2026) **TB-260004
==========================================================
1. New reports on payments with treasurywise, bankwise, payment_mode wise etc.
2. Payment Ageing report.

18.0.0.32 (30-NOV-2026) **TB-260004
==========================================================
1. Method for auto-populating due lines supports reconcillation.

18.0.0.33 (03-DEC-2026) **TB-260004
==========================================================
1. Bill rejection tag added.
2. Bill id field in payment.order.line has added with new domain to ignore already added bills.
3. Method modified to prevent added bills except held bills.
4. date modification in cash release check.
5. line-wise payment rejection and notification sending.

18.0.0.34 (04-DEC-2026) **AK-ZB
==========================================================
1. Debit Note (in_refund): the Pay button is replaced by a Receipt button (same action, conditions and context); Pay stays for the other move types.
2. New Debit Note Payments menu under Accounting > Vendors, listing the payments registered from Debit Notes.
3. Automatic Debit Note year-end scheduled action is now inactive by default.
4. Debit Note Year-End History menu is now visible in debug mode only.
5. Debit Note Receipts action: create and edit disabled through the action context.
6. "In Payment" status on bills now shows as "Paid" in amber; fully paid stays green "Paid" (label only, no logic change).
7. Register Payment wizard opened from the Debit Note Receipt button now shows the title "Receipt" instead of "Pay".

18.0.0.35 (07-DEC-2026) **TB-260004
==========================================================
1. Payment order line visibility modified.
2. Sending notifications to bill creator and reviewers when a payment order got rejected as a whole.
3. Rejection sub-status name changed from Bank Rejected to Payment Rejected.
4. Helper method to assign sun status when a bill got rejected in account move.

18.0.0.36 (07-DEC-2026) **TB-260004
==========================================================
1. payment order line selected checkbox vision enhancement.

18.0.0.37 (08-DEC-2026) **TB-260004
==========================================================
1. New report payment analysis.
2. logic changed to fetch/add bills which has been removed via trash can button in draft payment order. Earlier it wont show again.
3. payment order sub status copy attribute added.
4. column visibility modification on state field in payment order line.
5. method for order line rejection has modified to remove unlinking while rejection.

18.0.0.38 (08-DEC-2026) **TB-260004
==========================================================
1. Payment Mode domain changed.
2. When payment mode sleected and saved or modifed and saved then its associated bill's payment mode also synced.

18.0.0.39 (09-DEC-2026) **TB-260004
==========================================================
1. Removed rejected lines from bank status sheet.
2. total amount in payment order calculation method modified to consider rejected lines from review.

18.0.0.40 (09-DEC-2026) **TB-260004
==========================================================
1. Modified visibility of buttons to update status of various fields.
2. Modified write method to support posting of bank payment if there is rejected and paid cases in the lines.

18.0.0.41 (10-DEC-2026) **AK-ZB
==========================================================
1. Invoice/bill payment "In Payment" now shows as "Paid" and "Paid" as "Paid & Reconciled" on payment_state and status_in_payment, including the chatter tracking.
2. Ribbon for fully paid invoices/bills now shows "Paid & Reconciled" (green unchanged).
