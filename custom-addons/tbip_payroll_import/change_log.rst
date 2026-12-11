18.0.0.1 (13-July-2026) **SR-ZB
========================================================
New Module for payroll import and salary bill creation.

18.0.0.2 (15-July-2026) **SR-ZB
========================================================
Net salary payable calculation change .

18.0.0.3 (15-July-2026) **SR-ZB
========================================================
Bank  fetch central and matching bank journal fetching.

18.0.0.4 (16-July-2026) **SR-ZB
========================================================
Record rule for allowed segment for payroll.import  .

18.0.0.5 (16-July-2026) **SR-ZB
========================================================
Demo contact and product .

18.0.0.6(27-July-2026) **SR-ZB
========================================================
1.Create salary button restriction.
2.sso journal logic change.

18.0.0.7(27-July-2026) **SR-ZB
========================================================
salary bill lines fetch .

18.0.0.8(30-July-2026) **TB-210046
========================================================
1.Added noupdate in the contact data file.

18.0.0.9(23-October-2026) **SB
========================================================
1. Added action_open_export_template_wizard() in class PayrollImport
2. Introduced new transient class PayrollExportAccountWizard
3. Updated action_import() in class PayrollImportWizard
4. New Component PayrollComponentsPopover, added corresponding JS and XML 

18.0.0.10(27-October-2026) **SB
========================================================
1. Updted action_import() to fix account headers mismatch

18.0.0.11(28-October-2026) **SB
========================================================
1. Updated action_view_sso_vouchers() and added _create_sso_bill() in class PayrollImport
for changing SSO voucher to Pension Bill

18.0.0.12(09-November-2026) **SB
========================================================
1. Organization validation on payroll import.
2. Implemented Mass SSO collection model.

18.0.0.13(13-November-2026) **SB
========================================================
1. Added Loan repayment in payroll sheet and deducted from bills
2. Updated corresponding views  

18.0.0.14(18-November-2026) **SB
========================================================
1. Duplicate payroll lines
2. No same employee code in payroll sheet
3. Implemented Loan repayment bill creation
4. Added Tax revenue account field in settings
5. Updated corresponding views