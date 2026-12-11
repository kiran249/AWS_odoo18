18.0.0.1 (15-July-2026) **SR-ZB
========================================================
1. New Module for tier validation for guarantee registration.

18.0.0.2 (11-August-2026) **TB-260004
==========================================================
1. Introduced some workflow changes based on approve and reject in payment order.

18.0.0.3 (18-August-2026) **TB-260004
==========================================================
1. Methods for supporting reject.
2. Removed data xml for tier definition from manifest.

18.0.0.4 (19-August-2026) **TB-260004
==========================================================
1. Calling a method to check weekly cash release plan while reviewing a payment order.

18.0.0.5 (08-Sep-2026) **TB-260004
==========================================================
1. Added a extended method in tier validation to support tier validation by excluding some models to go without segment.

18.0.0.6 (16-Sep-2026) **TB-260004
==========================================================
1. Tier validation default data's name updated.
2. Cash balance check after payment order is updated against balance in account of journal id's default account.
Cron Job added for checking the balance availability of payment order in queue against bank balance.

18.0.0.7 (16-Sep-2026) **TB-260004
==========================================================
1. Moved bank balance checking method to this payment processing.

18.0.0.8 (25-Sep-2026) **TB-260004
==========================================================
1. change in server action of reset to draft in pay order.

18.0.0.9 (25-Sep-2026) **TB-260004
==========================================================
1. Added dependency to cash management module and checking of valid cash release while requesting a payment order approval.

18.0.0.10 (28-Oct-2026) **TB-260004
==========================================================
1. Added a method to check weekly cash release and bank balance as well as apply sub status based on this.

18.0.0.11 (04-Nov-2026) **TB-260004
==========================================================
1. Methods for checking the balance and weekly cash release seperately for Earmarked/EBF funds and Consolidated funds.

18.0.0.12 (06-Nov-2026) **TB-260004
==========================================================
1. Cash release plan rechecking when a payment's sub status is waiting for next cash release got modified with latest requirements 
    such as SoF.

18.0.0.13 (18-Nov-2026) **TB-260004
==========================================================
1. Added payment mode availability checking method in req validation method.

18.0.0.14 (20-Nov-2026) **TB-260004
==========================================================
1. Removed Old cron job for cash release check for in-queue payments.

18.0.0.15 (30-Nov-2026) **TB-260004
==========================================================
1. changed a field used in a validation method

18.0.0.16 (03-DEC-2026) **TB-260004
==========================================================
1. tier validation reject upgraded with custom rejection for the bills.

18.0.0.17 (07-DEC-2026) **TB-260004
==========================================================
1. Invoked rejection sub status assign method to assign 'Payment Rejected' in account move model.

18.0.0.18 (08-DEC-2026) **TB-260004
==========================================================
1. Payment order reject method modified to make the newly added wizard exclusievely for this model only.