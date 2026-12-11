18.0.0.0.1 (15-June-2026) **TB-260003
==========================================================
New module created.


18.0.0.0.2 (18-June-2026) **GP-ZB
==========================================================
Added validation to prevent selecting From and To accounts from the same account sub group for Between Chapters adjustments.


18.0.0.0.3 (22-June-2026) **GP-ZB
==========================================================
Corrected menu order of Adjustments
Added new Tier1 request model and fetched values
Added web ribbon based on clearance status
Changed adjustment T1 fetching logic as fetching from t1 request
Added granted value computation,revised distributed budget,balance in adjustment t1 request

18.0.0.0.4 (25-June-2026) **TB-260003
==========================================================
Replaced Granted field with Contingency, Undistributed Budget and Approved Additional Budget fields (grouped under "Budget Request Granted" header), populated from T1 adjustment lines on approval.
Updated Revised Distributed Budget, Granted Balance and Clearance Status computations to use the new fields, filtered Load to fetch only lines with requested budget, and renamed adjustment line label to "Undistributed Budget".


18.0.0.0.5 (26-June-2026) **GP-ZB
==========================================================
Added balance on budget request field in adjustment t1 lines and loaded it value form request.
Commented granded amount update function from write.

18.0.0.0.6 (26-June-2026) **GP-ZB
==========================================================
Added sum total and widget monetary to fields in adjustment t1.

18.0.0.0.7 (27-June-2026) **GP-ZB
==========================================================
Label rename of the adjusted amount to Budget adjustments.


18.0.0.0.8 (27-June-2026) **TB-260003
==========================================================
Add validations in write method for adjustment between line and chapter.

18.0.0.0.9 (30-June-2026) **TB-210050
==========================================================
removed tier1 domain for segment1 field in adjustment line and chapter

18.0.0.0.10 (01-July-2026) **GP-ZB
==========================================================
Changed the compute as onchange  for additional budget granted and amount granted in line and chapter level

18.0.0.0.11 (01-July-2026) **GP-ZB
==========================================================
Added clearance status and total requested computation.

18.0.0.0.12 (02-July-2026) **GP-ZB
==========================================================
Corrected the granted request line function and called in write.

18.0.0.0.13 (13-Aug-2026) **TB-210050
==========================================================
Added monetary widget to one2many comodel fields in chapter level

18.0.0.0.14 (25-Sept-2026) **JA-ZB
==========================================================
Added monetary widgets to monetary fields in budget adjustment

18.0.0.0.15 (5-Oct-2026) **JA-ZB
==========================================================
1. Added commitment amount in budget adjustment line
2. Added the sum of additional budget requested, balance on budget requested and amount granted in budget adjustment and adjustment request form view
3. Added a button to set clearence status as closed also another state fulfilled in clearence status and updated the compute method
4. Added a new menu for T2 adjustment requests, corrected the domain for both menus so that same model can act as t1 requests and t2 request  
5. Added a new button in T1 adjustment requests to get th T2 adjustments for the child organizations

18.0.0.0.16 (06-Oct-2026) **TB-210050
==========================================================
1. added old adjustment amount field in distribution.
2. added constrains for selecting accounts in chapter and line level.


18.0.0.1.7 (07-Oct-2026) **TB-210050
==========================================================
Added button for moving the record to close state in adjustment line and chapter.

18.0.0.1.8 (07-Oct-2026) **TB-210050
==========================================================
1. Bugfix for invisible condition in adjustment request - Typo
2. Added missing old adjustment field in the distributed budget

18.0.0.1.9 (07-Oct-2026) **TB-210050
==========================================================
added old adjustment amount field in Distribution view

18.0.0.1.10 (08-Oct-2026) **JA-ZB
==========================================================
Removed the bug of deleting all lines when t2 request fetched

18.0.0.1.11 (09-Oct-2026) **TB-210050
==========================================================
1. Changed the filter to fetch data from distribution to call active record.
2. Added old ajustmentment amount update in the adjustment Tier1 when revision is called.

18.0.0.1.12 (09-Oct-2026) **JA-ZB
==========================================================
1. Added T2 budget request sequence
2. Added readonly and sum attributes to necessary fields

18.0.0.1.13 (16-Oct-2026) **TB-210046
==========================================================
1. Added Authorisation Document

18.0.0.1.14 (16-Oct-2026) **TB-210050
==========================================================
1. correction in adjustment t1 revision creation to search segment1 along with account.
2. added force save attribute to adjustment fields and corrected the fetch in adjustment.

18.0.0.1.15 (25-Nov-2026) **JA-ZB
==========================================================
1. In t1 distributions made adjustment and revised distribution columns visible only if the adjustments are present

18.0.0.1.16 (30-Nov-2026) **TB-210050
==========================================================
1. correction in get views of adjusment t1 and request.


18.0.0.1.17 (01-Dec-2026) **TB-210050
==========================================================
1. change in the validation condition for receiving and giving amount to trigger value state is yet to move to pending approval instead of approved

18.0.0.1.18 (03-Dec-2026) **JA-ZB
==========================================================
1. Renamed Available Space field to Available Amount in Budget Adjsutment model