18.0.0.9 (05-JUNE-2026) **TB-260004
==========================================================

1. Added new state 'returned' and included in class variable...
2. Notify ordinators on re-approval
3. Generating procurement plan item id.
4. Added validations for Authorized Docs.

18.0.1.0 (12-June-2026) **TB-13430
==========================================================

1. Added is_fiscal_year_budget_approved related field on procurement.plan
2. action_approve removed all budget.distribution write-back code;
3. restart_validation override blocks with UserError when fiscal year budget is
   already approved; otherwise resets state to draft and sets Edit (Before Budget) sub_status.
4. _rejected_tier override sets sub_status to suspended type on tier rejection.

18.0.1.1 (22-JUNE-2026) **TB-13430
==========================================================

1. Removed tbip_base_revision from module dependencies — procurement plan tier validation can now be independently installed without the revision module.
2. Moved create_revision() call out of action_approve into tbip_procurement_revision.

18.0.1.2 (22-JUNE-2026) **TB-260004
==========================================================

1. Modified Action Approve metho managing the approval.
2. Added a new method called ordinator specific approval.
3. Added validation of budget_approval from fiscal year.
4. Automatic creation of consolidated plan and updation of lines.

18.0.1.3 (25-JUNE-2026) **TB-260004
==========================================================

1. Modified validate_tier method for bypassing mandatory comment if there is multiple plans approving in a single step.
2. Modified post reject method to adjust state value in consolidate plan model.

18.0.1.4 (29-JUNE-2026) **TB-13430
==========================================================

1. On final (ordinator) approval of the procurement plan, automatically
   submit the plan's draft Ad Hoc Projects for approval.

18.0.1.5 (30-JUNE-2026) **TB-260004
==========================================================

1. Return state is no longer required and is removed from procurement model also its associated methods as well.

18.0.1.6 (01-JULY-2026) **TB-13430
==========================================================

1. HOD approval defers consolidation until every linked Ad Hoc Project is resolved (approved/rejected).
2. Consolidated total excludes rejected Ad Hoc Project lines (treated as 0).
3. Restarting a plan's approval removes its consolidated line so draft plans no longer appear in consolidation.

18.0.1.7 (10-JULY-2026) **TB-13430
==========================================================

1. Restart and revision are now allowed after budget approval.
2. Revisions now use Before Budget Approval or After Budget Approval edit sub-statuses based on the fiscal-year budget status.
3. Added approved budget validation during restart and revision submission.
4. Added guidance to complete a Budget Adjustment (T02) when a revision exceeds the approved budget.

18.0.1.8 (04-Aug-2026) **TB-210053
==========================================================
Changed the position of approval history tab in form view

18.0.1.9 (31-OCT-2026) **TB-13430
==========================================================

A plan tier definition now covers its organization and every unit below it, so one Ordonator tier on the ministry approves the ministry and all its units; within HOD and Ordonator, a unit's own tier takes precedence over its parent's.
Fixed tier matching: organizations are matched by walking Parent (parent_path is not filled on analytic accounts), and segments 2-10 read as blank on the plan header.

18.0.1.10 (04-NOV-2026) **TB-13430
==========================================================

Request Approval now blocks plan lines with Est. Amount of zero or less, and on a revision posts the line changes from the previous version (before -> after, added, removed) to the chatter.

18.0.1.11 (05-NOV-2026) **TB-13430
==========================================================

Request Approval blocks plan lines whose Level 2 details total more than the line's Est. Amount, listing every such line.
Budget ceiling message simplified: names the line and shows the estimate against the approved budget.

18.0.1.12 (15-NOV-2026) **TB-13430
==========================================================

Restart Approval no longer checks line estimates against the approved budget, so a revision can be opened on a plan that is over budget and corrected. The check still runs on Request Approval.

18.0.1.13 (08-DEC-2026) **TB-13430
==========================================================

The Planning Calendar period message on Request Approval is now translatable (wrapped in _()).

18.0.1.14 (11-DEC-2026) **TB-13430
==========================================================

1. Consolidated line sequence / Item Line ID no longer repeats when a line was removed (next number = highest + 1).
2. A new HOD-approved plan puts an approved consolidated plan back to Under Review.
