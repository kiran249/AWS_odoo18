18.0.0.2 (20-May-2026) **TB-260003
==========================================================
Module converted into tbip format and bug fix due to print statement.

18.0.0.3 (17-JUL-2026) **SR-ZB
==========================================================
Action Confirm control in payment.

18.0.0.4 (17-JUL-2026) **SR-ZB
==========================================================
Confirm button hide in payment.

18.0.0.5 (18-August-2026) **TB-260004
==========================================================
1. Introduced new wizards for showing rejection options.
2. Methods for supporting reject a payment by selecting options from wizard.
3. Reject tier method modified to assist multiple types of rejection to support obligation revearse and 
   account move record to go draft state and become archived.
4. New security file for adding the wizard ACL.

18.0.0.6 (18-August-2026) **TB-260004
==========================================================
1. Previous version change_log updated.

18.0.0.7 (08-Sep-2026) **TB-260004
==========================================================
1. Restart validation method updated for updating workflow in sub status change.
2. Reject tier method extended to support extra wizard and sub status change.

18.0.0.8 (09-Sep-2026) **TB-260004
==========================================================
1. Updated reject_tier inherited method to support notification parallelly with reason with changed some of the logic to _rejected_tier method.
2, Updated _rejected_tier method by adding code of notification send with rejection reason from reject_tier.

18.0.0.9 (09-Sep-2026) **TB-260004
==========================================================
1. Modified a sub status fetching in restart validation method.

18.0.0.10 (18-Sep-2026) **TB-210046
==========================================================
1.Bug fix: An error occurs when the Confirm button is clicked on a payment. Remove the tier validation triggered during journal entry creation.
2.Updated the change log

18.0.0.11 (25-Sep-2026) **TB-260004
==========================================================
1. changed button name of reject, commented payment_order fetching.