18.0.0.0.1 (01-July-2026) **TB-260004
==========================================================
1. Created this new module to manage bill processing after bill creation.
2. Methods for sending notification and email including QR & barcode.

18.0.0.0.2 (02-July-2026) **TB-210046
==========================================================
1. Add Bill Processing menu under Vendors using standard vendor bill list/form views filtered by approved state.

18.0.0.0.3 (15-July-2026) **TB-210046
==========================================================
1. Add a context of bill processing

18.0.0.0.4 (23-July-2026) **TB-210046
==========================================================
1. Change the position of priority field in bill type

18.0.0.0.5 (23-July-2026) **TB-260004
==========================================================
1. Introduced new fields for self processing and treasury types in analytic account and journal entry model.
2. New groups were added for each of the treasury.
3. Removed ordonator approved and staying with the native status. Replaced its impact with sub status feature.
4. New menus and its actions were done.

18.0.0.0.6 (24-July-2026) **TB-210046
==========================================================
1.Added kanabn view for bill processing menus
2. Visibility of priority field

18.0.0.0.7 (24-July-2026) **TB-260004
==========================================================
1. Adjusted views for sub status field.
2. Introduced segment based validation for treasury type field.
3. New read and write access based on treasury type.
4. Email sending altered based on the treasury type.

18.0.0.0.8 (24-July-2026) **TB-260004
==========================================================
1. Treasury type added in account analytic model. Now default treasury type will come while creating the bill.
2. Some validations for treasury type were commented in previous version got uncommented.

18.0.0.0.9 (08-Sep-2026) **TB-260004
==========================================================
1. New model,view and menus for processed bills and notifications.
2. Security file got updated with the new model.

18.0.0.0.10 (16-Sep-2026) **TB-260004
==========================================================
1. Treasury type field added with invisible attribute.

18.0.0.0.11 (22-Sep-2026) **AK-ZB
==========================================================
1. Treasury type field xpath updated to use segment1.

18.0.0.0.12 (25-Sep-2026) **TB-260004
==========================================================
1. Added translations.

18.0.0.0.13 (08-Dec-2026) **TB-260004
==========================================================
1. Added copy=false attribute in sub status field of account move.
2. Added new field payment_mode in account_move.