18.0.0.1 (30-SEP-2026) **SR-ZB
==========================================================
Module for journal lock converted from (account_lock_to_date OCA module)

18.0.0.2 (01-Oct-2026) **GP-ZB
==========================================================
Skipped the onchange when the global date still equals the saved company value.

18.0.0.3 (07-OCT-2026) **SR-ZB
==========================================================
Warning Message for hard lock date.

18.0.0.4 (13-OCT-2026) **TB-210054 
==========================================================
Added configurable grace period support for fiscal period lock validations.

18.0.0.5 (15-OCT-2026) **TB-210054 
==========================================================
Reverted the grace lock period field and validations.

18.0.0.6 (16-OCT-2026) **SR-ZB
==========================================================
Period Lock Enhancement.

18.0.0.7 (06-NOV-2026) **SR-ZB
==========================================================
Period Lock Performance Enhancement and loading speed reduced.

18.0.0.8 (07-DEC-2026) **SR-ZB
==========================================================
Seperate Model for hard lock.

18.0.0.9 (07-DEC-2026) **AK-ZB
==========================================================
1. Chatter added on Hard Lock (account.hard.lock); Completed Financial Audit Statement documents field with change tracking.
2. New Upload Financial Audit Statement wizard (mandatory, .pdf, .xlsx, .xls, .doc, .docx) with the Hard Lock warning shown as an alert.
3. Notebook added on the Hard Lock form with a Financial Audit Statement page (read only), visible only when documents are uploaded.
