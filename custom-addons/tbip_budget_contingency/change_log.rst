18.0.0.0.1 (22-June-2026) **MS-ZB
==========================================================
1. Module creation for Budget Contingency

18.0.0.0.2 (30-June-2026) **GP-ZB
==========================================================
Added functionality to create revision of T1 Adjustment when approve contigency
Added contigency boolean in Analytic Account
Changed the Org,SoF segments domains.

18.0.0.0.3 (01-July-2026) **GP-ZB
==========================================================
Changed the sof domain via get_view()

18.0.0.0.4 (01-July-2026) **GP-ZB
==========================================================
Approved budget value fetching in onchange of account ,in budget contingency model.

18.0.0.0.5 (01-July-2026) **GP-ZB
==========================================================
Added computation for Balance on Budget Request in Contingency From.


18.0.0.0.6 (01-July-2026) **GP-ZB
==========================================================
Added functionality to create journal entry when approve contingency.

18.0.0.0.7 (18-July-2026) **GP-ZB
==========================================================
Seperated the menu as emergency advance and contingency advance.
Added functionality to fetch data from bills in emergency advance.

18.0.0.0.8 (20-July-2026) **SR-ZB
==========================================================
Emergency advance fetching and page name change.

18.0.0.0.9 (21-July-2026) **GP-ZB
==========================================================
Added new emergency account field,journal field.
Added emergency balance field in contingency model and added validation check based on balance when create JE.

18.0.0.0.10 (30-July-2026) **GP-ZB
==========================================================
For Emergency type in budget contigency added fuctioanlity to update in budget lines.

18.0.0.0.11 (16-Oct-2026) **210046
==========================================================
1. Added Authorization Document

18.0.0.0.12 (17-Oct-2026) **JA-ZB
==========================================================
1. Renamed Emergency menu and action to Emergency advance
2. Added a validation in Contingency advance that additional budget requested cannot exceed budget balance

18.0.0.0.13 (17-Oct-2026) **TB-210050
==========================================================
1. Added note field in contindency

18.0.0.0.14 (17-JUL-2026) **TB-260003
==========================================================
Added domain for segment1 field and plan with SOF as true is considered for domain not segment2 directly.

18.0.0.1.5 (5-NOV-2026) **TB-260003
==========================================================
Remove balance constrain for to.line in contigency and emergency.

18.0.0.1.6 (20-NOV-2026) **TB-210054
==========================================================
Added posted condition in fetch bills in emergency advance

18.0.0.1.7 (30-NOV-2026) **TB-210050
==========================================================
1. correction in contingency get views.
