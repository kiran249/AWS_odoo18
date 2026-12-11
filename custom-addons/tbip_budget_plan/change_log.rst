18.0.0.1 (27-MAR-2026) **TB-260003
==========================================================
Created a new module for Budget Plan in odoo.

18.0.0.2 (1-APR-2026) **TB-260003
==========================================================
Created a new module for Budget Plan in odoo.

18.0.0.3 (2-APR-2026) **JA-ZB
==========================================================
Changed the order of columns in budget plan import error report.

18.0.0.4 (6-APR-2026) **GP-ZB
==========================================================
Added active boolean flag in budget.plan model.

18.0.0.5 (8-APR-2026) **SR-ZB
==========================================================
menu of budget types to accounting configuration


18.0.0.6 (8-APR-2026) **SR-ZB
==========================================================
menu of budget types to budget configuration

18.0.0.7 (13-APR-2026) **TB-260003
==========================================================
Changed model from budget.type to budget.plan.type

18.0.0.8 (22-APR-2026) **TB-260003
==========================================================
menu rename from budget plan to Plan

18.0.0.9 (27-APR-2026) **TB-260003
==========================================================
1. Formula computed row were being excluded in other row with formula calculation.
2. Added default sequence to budget plan type.

18.0.1.0 (28-APR-2026) **TB-260003
==========================================================
Loading issue in opening form view and tab switching of form view in budget plan

18.0.1.1 (04-MAY-2026) **GP-ZB
==========================================================
Removed few warnings from this module.

18.0.1.2 (12-MAY-2025) **TB-260004, **TB-260003
==========================================================
1. Introduced Authorization Docs in budget plan model.
2. Menu item order rearrangement.

18.0.1.3 (19-MAY-2025) **TB-260003
==========================================================
Menuitem parent id and sequence change. 

18.0.1.4 (20-JUNE-2025) **GP-ZB
==========================================================
Added translate true attribute to budget plan type's name field.

18.0.1.5 (22-JUNE-2025) **TB-210050
==========================================================
modified compute function of display name field in budget row item to support translation and changes state field confirm key to approved in budget.plan

18.0.1.6 (07-Aug-2025) **TB-210053
==========================================================
Hided active-draft buttons and added new values in state for tier validations

18.0.1.7 (22-SEP-2025) **TB-260003
==========================================================
Monetary formatting of values based on the monetary scaling configuration in impactpro settings. 

18.0.1.8 (12-OCT-2025) **TB-210050
==========================================================
Translation fix for json data in budget plan.

18.0.1.9 (14-OCT-2025) **TB-210050
==========================================================
1. Removed state = active domain for budget_plan_type_id field.
2. adde state field in xml

18.0.2.0 (16-OCT-2025) **TB-210046
==========================================================
1.Export Template label fix 

18.0.2.1 (22-Nov-2025) **TB-210050
==========================================================
1.Added a feature to delete the row in budget plan automatically when the configured data is deleted.

18.0.2.2 (7-Dec-2026) **TB-260003
==========================================================
1. Change the display format for the each cell in in budget plan matrix table. Removed K,M,B display for each cell.
2. Added field for holding the current format in budget plan based onchange format change on header.