18.0.0.0.1 (02-June-2026) **TB-260003
==========================================================
1 .Adds Distribution menu under Budget with Advance Budget submenu,
advance.budget model with fiscal year and advance amount fields. 

18.0.0.0.2 (04-June-2026) **TB-260003
==========================================================
Added Teir1 distributions menu and functionality.

18.0.0.0.3 (04-June-2026) **TB-260003
==========================================================
Added budget parameter fields in COA.

18.0.0.0.4 (05-June-2026) **TB-260003
==========================================================
Changed fetch data functionality from approved budget module.

18.0.0.0.5 (09-June-2026) **ZB-MS
==========================================================
Advance spent calculation added in advance budget.
Distribution logic change

18.0.0.0.6 (09-June-2026) **TB-260003
==========================================================
1. Merged approved budget into budget distribution module due to avoid circular import. 
2. Made segment1 field mandatory, Label rename, Added domain for ceiling type field in advance budget based on budget type. 

18.0.0.0.7 (10-June-2026) **ZB-MS
==========================================================
Distribution logic changes.

18.0.0.0.8 (10-June-2026) **ZB-MS
==========================================================
Distribution Revenue/expenditure tabs added.

18.0.0.0.9 (11-June-2026) **TB-260003 
==========================================================
1. Budget approved boolean computations, Label changes distribution models, advance budget creation validation when budget is approved. 
2. Default amount for approved budget field in approved budget line from planned amount. 

18.0.0.0.10 (11-June-2026) **ZB-MS
==========================================================
Actual and Advance spent calculation.

18.0.0.0.11 (12-June-2026) **ZB-MS,GP-ZB
==========================================================
1.Advance spent and balance computation in advance budget lines.
2.Changed the budget balance check logic with fiscal years budget approved flag.

18.0.0.0.11 (12-June-2026) **ZB-MS,GP-ZB
==========================================================
Added allocation percentage field in CoA.

18.0.0.0.13 (15-June-2026) **GP-ZB
==========================================================
Changed the values of allocation status to Activated and Not Activated

18.0.0.0.14 (19-June-2026) **GP-ZB
==========================================================
Change menu name and action name as T1 - T2 Distribution.

18.0.0.0.15 (22-June-2026) **GP-ZB
==========================================================
Change menu name and action name as T1 >> T2 Distribution.

18.0.0.0.16 (23-June-2026) **GP-ZB
==========================================================
Distribution menu name changed to Allocated Budget

18.0.0.0.17 (27-June-2026) **GP-ZB
==========================================================
Added sum total and widget monetary for line fields of advance budget
Changed the value fetching of actual amount in advance budget.Changed as fetch from previous year's amount from analytic item.

18.0.0.1.8 (29-June-2026) **TB-210050
==========================================================
export import feature approved budget
added approved budget remarks


18.0.0.1.9 (14-Aug-2026) **GP-ZB
==========================================================
Made the line_type field and a few fields in the T1 Distribution lines editable to allow manual line additions temporarily.

18.0.0.1.10 (14-Aug-2026) **GP-ZB
==========================================================
Just commented a constrain _check_approved_distribution in t1 distribution line as suggesed by T05 team.

18.0.0.1.11 (28-Sept-2026) **JA-ZB
==========================================================
1. Removed compute from advance_amount and created a new computed field for it, 
   added a validation if advance amount exceeds the computed advance amount it raises a validation.
2. Added a record rule in approved budget lines to restrict the read access of lines

18.0.0.1.2 (07-OCT-2026) **TB-260003
==========================================================
Approved budget fetch summary data logic change based on chpaters. 

18.0.0.1.3 (08-OCT-2026) **TB-210050
==========================================================
1. Corrected domain for segment1 field in distribution t1
2. added active field in distribution, approved and advance model

18.0.0.1.4 (09-OCT-2026) **TB-210050
==========================================================
1. added approved state condition to fetch data from statement in approved, advance and distributed budget.

18.0.0.1.5 (09-OCT-2026) **TB-260003
==========================================================
bug fix - In t1 to t2 distributions - issue in distribute approved budget functionality based on the chapter. 

18.0.0.1.6 (09-OCT-2026) **JA-ZB
==========================================================
Correct button style bug - Addedn class attribute to the button

18.0.1.7 (09-OCT-2026) **TB-210050
==========================================================
Added constrain in advance budget to restrict accounts which are not selected in previous year approved budget

18.0.1.8 (09-OCT-2026) **TB-210050
==========================================================
Added '_' to computed label fields in advance budget line.

18.0.1.9 (09-OCT-2026) **TB-210046
==========================================================
1.Added the Account Group column to the XLSX template.

18.0.2.0 (16-OCT-2026) **TB-210050
==========================================================
enahanced approved budget export/import.

18.0.2.1 (17-OCT-2026) **TB-210050
==========================================================
1. added validation for Budget allocation parameters in COA.
2. Added state field in approved budget tree view.

18.0.2.2 (18-OCT-2026) **TB-210050
==========================================================
changed validation in fetch in approved budget

18.0.2.3 (30-OCT-2026) **TB-210046
==========================================================
1. Added a widget to the T1 and T2 distribution organizations.

18.0.2.4 (03-NOV-2026) **TB-210050
==========================================================
Added allocation parameter model to mass update the paramters in chart of account based on approval.

18.0.2.5 (04-NOV-2026) **TB-210050
==========================================================
Removed sql constrain for allocation parameter and added parameter fields in fetch

18.0.2.6 (16-NOV-2026) **TB-210050
==========================================================
Domain corection for segment1 field in budget ditribution lines

18.0.2.7 (25-NOV-2026) **TB-210050
==========================================================
corrected get view to allow parent and its child in segment fields based on the allowed segemnt set to user.

18.0.2.8 (25-NOV-2026) **JA-ZB
==========================================================
1. Added Validations in t1 distributions for restricting the the duplication of records for same org and same fiscal year. 
2. Hided manual distribution column from distribution t1


18.0.2.9 (25-NOV-2026) **TB-210050
==========================================================
1. correction in get views in budget distribution.