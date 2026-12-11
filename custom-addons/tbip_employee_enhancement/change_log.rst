18.0.0.1 **GP-ZB
==========================================================
New module added tbip_employee_enhancement


18.0.0.2 **GP-ZB
==========================================================
Changed the validation of designation as if no record found, then create designation.
Also set the account no to corresponding bank account.

18.0.0.3 **SB
==========================================================
1. Added new fields employee_type to HrEmployee class
2. Added _sql_constraints for handling unique employee_no
3. _compute_display_name to showcase employee(name + no)  
4. Updated write() to handle substatus on approval request
5. Inherited SubStatus and added new value in selection field
6. Updated action_import() to validate records importing before creation
7. Moved Employee Import Template and uploading sheet to cog menu(added corresponding JS, and XML file)

18.0.0.4 (06-NOV-2026) **SB
==========================================================
1. Updated action_download_employee_template() in HrEmployee to add employee type
2. Updated _validate_sheet(), _create_records() and added _employee_type_key() in EmployeeimportWizard 
for allowed organization validation on importing employees

18.0.0.5 (09-NOV-2026) **SB
==========================================================
1. Updated write() to add substatus suspended on approval  