18.0.1.0.1 (16-June-2026) **TB-210046
==========================================================
1. Module converted into tbip format from PESOL app store (Account Move Tier Validation)
2. Add Change log file

18.0.1.0.2 (24-June-2026) **SR-ZB
==========================================================
cash plan checking while aproval of bill.

18.0.1.0.3 (30-June-2026) **SR-ZB
==========================================================
cash plan checking remove for testing.

18.0.1.0.4 (01-July-2026) **TB-260004
==========================================================
1. Added a method call in account move post validation server action.
2. Added a dependency to ImpactPRO Bill Processing module.


18.0.1.0.5 (08-July-2026) **SR-ZB
==========================================================
Calling cash plan validation function if enable cash plan true.

18.0.1.0.6 (15-July-2026) **TB-210046
==========================================================
1. Added a Ordinator Approval Workflow for Bill Processing

18.0.1.0.7 (16-July-2026) **SR-ZB
==========================================================
Calling cash plan validation function if enable cash plan true.

18.0.1.0.8 (17-July-2026) **SR-ZB
==========================================================
Action Confirm control in bill.

18.0.1.0.9 (21-July-2026) **SR-ZB
==========================================================
Confirm button hide in account.move

18.0.1.0.10 (23-July-2026) **TB-260004
==========================================================
1. Removed Ordinator approved status and its associated methods.
2. Introduced new sub status.
3. Some workflow changes were made due to the status removal we introduced.

18.0.1.0.11(26-July-2026) **SR-ZB
==========================================================
1. 0 amount validation restrict.

18.0.1.0.12(26-July-2026) **SR-ZB,GP-ZB
==========================================================
Corrected an indendation error.

18.0.1.0.13(27-July-2026) **SR-ZB,GP-ZB
==========================================================
o amount  error.

18.0.1.0.14(28-July-2026) **SR-ZB
==========================================================
Validation for off budget amount availability .
Validation for off recieve/refund empty line  Validation.

18.0.1.0.15 (29-July-2026) **TB-260004
==========================================================
1. Rebased with latest update from T07 team.
2. Added validation checking of treasury type in request validation but commented for the time being.
3. Added workflow management code associated to the post tier review actions.
4. Sub status values added based on the restart validation and in set to draft methods also.

18.0.1.0.16(04-Aug-2026) **TB-210053
==========================================================
Changed the position of approval history tab in form view

18.0.1.0.17(11-Aug-2026) **SR-ZB
==========================================================
Authorization Document for bill.

18.0.1.0.18 (08-Sep-2026) **TB-260004
==========================================================
1. New method for notification and called in server action for sending notification to treasury operation.

18.0.1.0.19 (16-Sep-2026) **TB-260004
==========================================================
1. Modified ready to process substatus label.
2. Sub status field in Journal entry is now visible only for vendor bills.

18.0.1.0.20 (17-Sep-2026) **SR-ZB
==========================================================
Tier validation for new set of segments from and to for inter government transfer.

18.0.1.0.21 (22-Sep-2026) **TB-260004
==========================================================
1. Automatically post the vendor bill once the bill got approved via Treasury head approve server action.

18.0.1.0.22 (07-OCT-2026) **SR-ZB
==========================================================
Invisible condition for sub status lable.

18.0.1.0.23 (09-OCT-2026) **SR-ZB
==========================================================
Notification for inter gov transfer while unavailable balance.

18.0.1.0.24 (14-OCT-2026) **SR-ZB
==========================================================
Called Smart Cash Financial Limit method from request_validation()

18.0.1.0.25 (27-OCT-2026) **SB
==========================================================
1. Tier definitions now match a bill on the segments they specify, blanks meaning any, and the definition specifying the most segments is used.
2. Updated request_validation() in class TierValidation to check minimum bill amount.
3. Added _check_bill_minimum() in AccountMove class

18.0.1.0.26 (27-OCT-2026) **TB-13430
==========================================================
Tier definitions are now ranked only among those that apply to the bill, so a definition written for another bill type can no longer outrank and suppress the matching one.

18.0.1.0.27 (28-OCT-2026) **AK-ZB
==========================================================
1. The last approver of a Debit Note is in the Confirm / Post group, the Debit Note is posted automatically on approval.
2. Debit Note: the reason entered when rejecting a tier is now shown in the chatter.

18.0.1.0.28 (28-OCT-2026) **SB
==========================================================
1.  Updated request_validation() in class TierValidation for creating tax voucher.

18.0.1.0.29 (06-Nov-2026) **TB-260004
==========================================================
1. Message in notification modified.

18.0.1.0.30 (17-NOV-2026) **TB-13430
==========================================================
1. Set Bill Ready for Processing (Ordinator) now also posts the bill, so the journal entries and obligation are created before bill processing. The Treasury approvals stay open.
2. A posted bill with open approvals still shows the reviews and the Validate / Reject buttons.
3. Treasury Inspection and Treasury Head approvals on an already posted bill only move the sub status; the bill is not posted again.
4. Restart Approval, or a reject that sets the bill to draft, on a bill posted at the Ordinator step now resets it to draft properly, so the journal entries and obligation are removed.5. Set Bill Ready for Processing is skipped when the bill is already posted, so the Treasury approvals after the Ordinator no longer fail.

18.0.1.0.31 (20-Nov-2026) **SB
==========================================================
1.  Updated AccountMove and its views to handle smartcash.
18.0.1.0.32 (20-NOV-2026) **TB-13430
==========================================================
1. Rejecting a posted bill at a Treasury step no longer gives "Missing Record" when the reject sets the bill back to draft (history and reject notification are written before the reset).
