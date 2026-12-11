18.0.0.0.1 (11-June-2026) **TB-260003
==========================================================
1. Adds Budget Allocation menu under Budget with the budget.allocation model
(name, fiscal year, allocation type, allocation method, periodicity, state) and
its segmented budget.allocation.line lines. Data fetched from distributions and validations added.


18.0.0.0.2 (12-June-2026) **MB-ZB
==========================================================
1. Allocation developments

18.0.0.0.3 (13-June-2026) **MB-ZB
==========================================================
1. Allocation Calculations

18.0.0.0.4 (13-June-2026) **MB-ZB,GP-ZB
==========================================================
1.Allocation Budget tab and allocate values.
2.Added show parent account true context to needed functionalities.

18.0.0.0.5 (15-June-2026) **MB-ZB,GP-ZB
==========================================================
Corrected the duplicate lines create when allocate button triggers twice.

18.0.0.0.6 (15-June-2026) **TB-260003
==========================================================
1. Bug fix - Access issue when opening the record of allocation. 
2. Added self.allocated_line_ids.unlink() in action_fetch_distributed_budget function.

18.0.0.0.7 (16-June-2026) **MS-ZB
==========================================================
1. Added allocation_percentage field to budget allocation.
2. added 'actual fetched amount' field to budget allocation.
3. Actual fetch functionality changes

18.0.0.0.8 (19-June-2026) **MS-ZB
==========================================================
1. Revised distribution field changes

18.0.0.0.9 (29-June-2026) **TB-210046
==========================================================
1. Added Fetch Commitment & Planned Procurement

18.0.0.0.10 (21-JUL-2026) **SR-ZB
==========================================================
Commitment to Commitment / Obligations.

18.0.0.0.11 (18-Aug-2026) **TB-210053
==========================================================
Added a monthly allocation factor field to scale the calculated allocated budget amount

18.0.0.0.12 (25-Sept-2026) **JA-ZB
==========================================================
Added allocation percentage in budget allocation lines

18.0.0.0.13 (28-Sept-2026) **JA-ZB
==========================================================
Created a new model consolidated budget allocation model to fetch the budget allocation based year, periodicity etc

18.0.0.0.14 (29-Sept-2026) **JA-ZB
==========================================================
Renamed menu and action of consolidated budget allocations

18.0.0.0.15 (30-Sept-2026) **JA-ZB
==========================================================
1. Added commitment and planned procurement fields to allocated lines and completed the method for fetching commitment and procurement line data

18.0.0.0.16 (06-Oct-2026) **TB-210050
==========================================================
changed the Calculations related to percentage allocation method for the allocated amount.

18.0.0.0.17 (07-Oct-2026) **JA-ZB
==========================================================
commitment fetching column correction

18.0.0.0.18 (09-Oct-2026) **TB-210050
==========================================================
corrected fetch distribution function to fetch only the active distribution record.

18.0.0.0.19 (17-Oct-2026) **210046
==========================================================
1. Added Authorization Document

18.0.0.0.20 (17-Oct-2026) **210050
==========================================================
adde segment in consolidate allocation

18.0.0.0.21 (17-Oct-2026) **260003, 210050
==========================================================
1.added validation in allocation to restrict allocated amount to not be more than distributed amount.
2.correct access error in allocation when view type account is selected.

18.0.0.0.22 (30-Oct-2026) **TB-210050
==========================================================
1.correction in budget allocation get views