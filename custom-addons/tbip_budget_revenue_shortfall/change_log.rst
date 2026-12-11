18.0.0.0.1 (25-June-2026) **TB-210050 & TB-260003
==========================================================
Initial creation of budget.revenue.shortfall model with
revenue.shortfall.lines, auto-generated RSF sequence,
fiscal-year scoping, chatter, and list/form views under
the Budget Distribution menu and its functionalites


18.0.0.0.2 (1-July-2026) **TB-260003
==========================================================
balance computation changes and label changes. 


18.0.0.0.3 (1-July-2026) **TB-260003
==========================================================
Added abs() function for computed fields. 

18.0.0.0.4 (2-July-2026) **TB-260003
==========================================================
Added Total Projection % computed field in revenue shortfall lines

18.0.0.0.5 (2-July-2026) **TB-260003
==========================================================
Add store true and added new field to holds 100 - total revenue shortall%

18.0.0.0.6 (08-Oct-2026) **JA-ZB
==========================================================
Added commitment amount in revenue shortfall lines

18.0.0.0.7 (16-Oct-2026) **JA-ZB
==========================================================
1. Added commitment amount in revenue shortfall expenditure lines and removed from revenue lines
2. Added a validation that proposed expenditure reduction cant exceed commitment
3. Added authorization documents in revenue shortfall

18.0.0.0.8 (16-Oct-2026) **JA-ZB
==========================================================
1. Updated the commitment fetching method

18.0.0.0.9 (17-Oct-2026) **JA-ZB, TB-210046
==========================================================
1. Added a validation that revenue shortfall can be created only 6 months after the selected fiscal year start date
2. Authorization document res_model correction xml

18.0.0.1.0 (18-Oct-2026) **TB-210050
==========================================================
1. added missing import related to date

18.0.0.1.1 (29-Oct-2026) **TB-210050
==========================================================
Added impactPRO setting for 6 month validation for revenue shortfall