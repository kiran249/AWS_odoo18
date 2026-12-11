18.0.0.33 (17-June-2025) **TB-260003
==========================================================
Module converted into tbip format

18.0.0.34(08-Jul-2026) **SR-ZB
==========================================================
Corrected the window action definition to use 'ir.actions.act_window' instead of 'act_window'.

18.0.0.35(16-SEP-2026) **TB-260003
==========================================================
Fixed IndexError on payment Confirm when the payment's move has no payable/receivable line (e.g. cash/cheque payments). 
Allocation is now skipped in that case so the payment posts normally.

18.0.0.36(16-OCT-2026) **TB-260004
==========================================================
1. String of cheque no modified with Cheque Serial No.
2. Visibility method of cheque got modified.