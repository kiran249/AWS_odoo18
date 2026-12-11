
18.0.0.0 (07-April-2026) **
==========================================================
New Modules for Budget Calendar.

18.0.0.1 (08-April-2026) **
==========================================================
Menu change

18.0.0.2 (09-April-2026) ** MS-ZB
==========================================================
Fiscal year Onchange

18.0.0.3 (09-April-2026) **JA-ZB
==========================================================
1. Made all date fields in budget calendar and lines datetime fields
2. Created two new date time fields in budget calendar lines - actual start date and actual end date
3. Created a button to update the records of models and their states based on the fiscal year

18.0.0.4 (09-April-2026) **SR-ZB
==========================================================
upload record state fix in calendar

18.0.0.5 (13-April-2026) **GP-ZB
==========================================================
Removed the js,xml,css unwanted files.
Removed tbip_budget_plan from depends.

18.0.0.6 (28-April-2026) **SR-ZB
==========================================================
Corrected actual start date fetching issue and budget ceiling document fetching issue.

18.0.0.7 (28-April-2026) **GP-ZB
==========================================================
Renamed record string to Document.

18.0.0.8 (29-April-2026) **GP-ZB
==========================================================
Renamed state field string to Status in list view of calendar.

18.0.0.9 (30-April-2026) **JA-ZB
==========================================================
Removed warnings related to this module.

18.0.0.10 (12-May-2026) **SR-ZB
==========================================================
Status duration added,domain for calendar lines

18.0.0.11 (14-May-2026) **JA-ZB
==========================================================
1. Added start date and responsible user in calendar lines
2. Added a button to fetch calendar operations in budget circular

18.0.1.2 (19-May-2026) **TB-260003
==========================================================
Menu items change as per new menus structure.

18.0.1.3 (20-May-2026) **SR-ZB
==========================================================
Dependency of tbip_statusbar_time_widget

18.0.1.4 (20-MAY-2026) **TB-210046
==========================================================
Add auth.document.mixin to the model's _inherit list.

18.0.1.5 (25-Sep-2026) **JA-ZB
==========================================================
1. Added public holiday and weekend validation in budget calendar start and end dates
2. Added a button to copy the previous year budget calendar lines

18.0.1.6 (16-Oct-2026) **TB-210050
==========================================================
1. added notification feature for escalation.

18.0.1.7 (19-Oct-2026) **TB-260003
==========================================================
- Budget Calendar & Calendar Line: check public holiday before weekend on date fields.
- A date that is both now reports "public holiday" instead of "weekend".

18.0.1.8 (19-Nov-2026) **TB-210050
==========================================================
Added cron job for the notification in budget calendar.

18.0.1.9 (7-Dec-2026) **TB-260003
==========================================================
Changed the status field computation in calendar line. 
If the any one record is mapped in doc ref its state will be mapped to status in calendar line. 
If no doc ref is mapped all of its records will be considered for the status computations. 
If all records are approved status = approved, if any one is pending It'll will be shown as in progress, etc.
