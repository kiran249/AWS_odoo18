
18.0.0.0.58 (04-June-2026) **SB
==========================================================

* Added New Date Fields and Validations on this Fields
* Updated the Views(Procurement Plan)
* Added Auto Fetch Methods 
* Fixed Auto Fetch Issues

18.0.0.0.59 (05-June-2026) **SB
==========================================================

* Method to fetch Estimated Cost From corresponding project
* Field Param Updates

18.0.0.0.60 (05-JUNE-2026) **TB-260004
==========================================================

1. Introduced Authorization Docs in procurement plan model.
2. Consolidated lines are now shown per plan only.
3. Drill down option done for consolidated plans.
4. Specific line validations in consolidated lines.
5. Added a wizard for entering return reason.
6. Added state field in consolidated plan model.
7. Added new state value 'returned' in procurement plan model.
8. Updated load method in consolidated plan model.
9. Created Notification method when a line is returned.
10.Created a method for showing a message when consolidated lines values got updated.

18.0.0.0.61 (12-June-2026) **TB-13430
==========================================================

1. Added end_date field on procurement.plan related to planning_calendar_id.review_end_date.
2. _compute_is_readonly computes is_readonly = True when today is past planning_calendar.date_to.
3. Added is_carried_over Boolean field to distinguish lines copied from an approved revision vs newly added lines.

18.0.0.0.62 (22-JUNE-2026) **TB-260004
==========================================================

1. Introduced new fields for supporting visibility of buttons.
2. Added new button for Approving lines as whole.
3. Methods for status checking, refresh lines.
4. COmmented and hided some butons and methods which may be no longer required.

18.0.0.0.63 (25-JUNE-2026) **TB-260004
==========================================================

1. Added ondelete cascade for plan_id in consolidated lines model.
2. Added new computed method and boolean field for visibility management of Button forapproving all procurement lines.
3. Label and field adding in Tier one consolidated views.
4. Modified state value checking method.

18.0.0.0.64 (26-June-2026) **SB
==========================================================

* Updated Calendar Validations on date fields
* Added New field in Procurement Plan
* Updated onchange method to fetch budget code
* New field in res_config_settings and added constarin on procurement plan

18.0.0.0.65 (29-June-2026) **SB
==========================================================

* Total Amount Validation in Product Segment Details
* Removed purchase requisition menu
* Added New smart tab to create project


18.0.0.0.66 (29-JUNE-2026) **TB-13430
==========================================================

1. Added Ad Hoc Project creation and count button on the Procurement Plan.
2. Added Ad Hoc Project field on plan lines, filtered to the current plan.
3. Auto-fill segments, budget code and estimated amount on project selection.
4. Estimated amount picks the fiscal-year value (In-Year / Multi-Year).
5. Fixed Ad Hoc Project dropdown crash on edited plans.

18.0.0.0.67 (30-JUNE-2026) **TB-260004
==========================================================

1. Additional visibility added for Approve All Plans buttons so that from now onwards respective ordinators can view the button only.
2. Return state is no longer required and is removed from procurement model also its associated methods as well.

18.0.0.0.68 (01-JULY-2026) **TB-13430
==========================================================

1. Consolidation is deferred while a linked Ad Hoc Project is Draft/Pending; HOD approval still proceeds and the plan shows "Awaiting Ad Hoc Project Approval".
2. Ad Hoc status on the plan line now reflects Draft/Pending/Approved/Rejected.
3. Rejected Ad Hoc Project lines are consolidated with amount 0.
4. Ad Hoc Status and Ad Hoc Project columns are shown only when the plan has Ad Hoc Projects.
5. Budget code falls back to the category/sub-category account for non-project lines.

18.0.0.0.69 (02-JULY-2026) **TB-13430
==========================================================

1. Added Unit Submission Status on the Consolidated Plan: per-unit Pending / Submitted / Awaiting Ad Hoc list (Tier 1 + Tier 2 units) with a coverage summary.
2. Fixed the Ad Hoc Projects count and columns disappearing while editing a plan (count now uses the saved record id); guarded when the Project module fields are not installed.
3. Added the Cancelled state to the procurement plan.
4. Fixed a module load error by disabling the obsolete consolidated return wizard view.
5. Added a "linked projects updated" banner on the procurement plan: when a linked project's segments/amount change, affected draft 
   lines are highlighted with a Refresh Lines action to re-pull the values (draft-only).


18.0.0.0.70 (03-JULY-2026) **TB-13430
==========================================================

1. Added a daily scheduled action that notifies the responsible officers (Planning Calendar lines) to start the 
   Annual Procurement Plan when a planning window is open; each open window notifies once (re-notifies if re-opened).
2. Added a constraint enforcing that each procurement plan Line ID (procurement_plan_item_id) is unique within its plan.
3. Procurement plan lines removed from an already-approved plan are archived (active=False, kept for audit) instead of hard-deleted; 
   lines on never-approved (draft/pending) plans are still deleted.

18.0.0.0.71 (07-JULY-2026) **TB-260004
==========================================================

1. Made the tier 2 level consolidation list view into a groupby level view with a custm group name.

18.0.0.0.72 (08-July-2026) **SB
==========================================================

1. Added new fields po_amount and remaining_balance in procurement plan line
2. Updated level2 views and fields
3. Updated validation methods

18.0.0.0.73 (08-July-2026) **TB-13430
==========================================================

1. Added automatic field population when selecting Ad Hoc or standard projects on Procurement Plan lines.
2. Improved Ad Hoc Project persistence and column visibility during editing.
3. Standardized the Procurement Plan line layout and organization handling.
4. Added an Approved Budget column and Fetch Budget action to retrieve approved budget balances and highlight over-budget lines.

18.0.0.0.74 (09-JULY-2026) **TB-13430
==========================================================

1. Added automatic field population for Ad Hoc and standard project selection on Procurement Plan lines.
2. Improved Ad Hoc Project persistence and visibility during editing.
3. Standardized the Procurement Plan line layout and organization handling.
4. Added Approved Budget retrieval with budget validation and over-budget highlighting.

18.0.0.0.75 (10-JULY-2026) **TB-13430
==========================================================

1. Plan revisions now start with a clean approval, mail, and audit history.
2. Fixed duplicate follower errors when creating Procurement Plan revisions.
3. L2 product details now auto-populate segments and Budget Code while remaining editable.
4. Archived plans are marked Inactive and excluded from consolidation.
5. Approved Budget and Fetch Budget are available only after fiscal-year budget approval.

18.0.0.0.76 (14-July-2026) **SB
==========================================================

* Added new button in Procurement Plan Line
* Added new method in procurement_plan_line.py for corresponding button

18.0.0.0.77 (14-July-2026) **TB-13430
==========================================================

1. Fetch Budget now matches at L2 (per detail row) and sums to L1; falls back to L1 segments when there are no L2 rows.
2. Match needs Budget code & Organization + Source; Program and Geo included when set.

18.0.0.0.78 (18-July-2026) **SB
==========================================================

* State field - Approved changed to Ordinator Approved
* Changed the label of the Product field to Expense in level-2 of Annual procurement plan.

18.0.0.0.79 (19-July-2026) **TB-13430
==========================================================

1. Planning Calendar: removed the validation that blocked plan/review dates earlier than today.

18.0.0.0.80 (20-July-2026) **TB-13430
==========================================================

1. Single Project Code field (approved projects only); selecting it auto-fills Project Segment and related segments.
2. Removed Ad Hoc Project, Ad Hoc Status, and Ad Hoc Projects button (legacy fields retained for compatibility).
3. Select Combination now also carries the Project Code to pulled lines.
4.Config-driven project segments: plan lines now auto-map, label, and store the company's configured project segments, 
  ensuring correct values across any analytic segment layout.

18.0.0.0.81 (21-July-2026) **SB
==========================================================

1. Updated all the monetary fields with widget="monetary" in Annual Procurement Plan and Level2  
2. Updated form view on button positioning

18.0.0.0.82 (21-JULY-2026) **TB-260004
==========================================================
1. Added domain in budget code in procurement plan detail model

18.0.0.0.83 (21-JULY-2026) **TB-260004
==========================================================
1. Solved an internal error occured in budget_code

18.0.0.0.84 (22-JULY-2026) **TB-13430
==========================================================

1. Fetch Budget now uses exact segment and Budget Code matching against the approved fiscal-year budget.
   L2 matches are summed to L1; otherwise, L1 is matched directly.

18.0.0.0.85 (23-OCT-2026) **TB-13430
==========================================================

1. Fetch Pending from Previous Year pulls the unexecuted items from last financial year's approved plan into a draft plan.
2. Added a Revisions smart button on the procurement plan.

18.0.0.0.86 (26-OCT-2026) **TB-13430
==========================================================

1. The ad hoc project link no longer stamps Procurement Plan Reference; the project derives it from the plan lines.


18.0.0.0.87 (31-OCT-2026) **TB-13430
==========================================================

1. Fixed Approve All Plans on the consolidated plan crashing (validate_tier() takes 1 positional argument); it now approves the Ordonator review of each HOD-approved plan.

18.0.0.0.88 (04-NOV-2026) **TB-13430
==========================================================

1. Plan line Details (L2): From / To renamed to Procurement Start Date / Procurement End Date.
   Approved Budget is fetched automatically once the fiscal-year budget is approved, when a line is
   created or its combination, budget code or details change.
2. Procurement Start Date must be on or before Procurement End Date, and both must fall within the
   plan's fiscal year.
3. Revision lineage: each line of a revision records the line it was revised from (Revised From), and
   shows that line's Est. Amount as Previous Est. Amount (column shown on revised plans only).
4. Procurement Plan Item IDs are never regenerated: a revision keeps each line's original ID, and a
   line added in the revision gets the next number under the plan's original reference.
5. Removing a line carried over into a revision archives it (kept for audit) instead of deleting it;
   a revision with removed lines shows them in a read-only Removed Lines tab.
6. Contracts/POs linked to the previous version's lines move to the matching lines when the revision
   is approved.
7. Added Est. Amount > 0 check and the revision line-change log (before -> after, added, removed),
   called from Request Approval.

18.0.0.0.89 (05-NOV-2026) **TB-13430
==========================================================

1. Level 2 details exceeding the line's Est. Amount are blocked when the line or its details are
   edited and again on Request Approval, but no longer when a revision copies the plan, so a
   revision can be created from a plan whose figures are out of step.
2. Budget Code on a plan line can be selected (same accounts as Level 2) when the source project / combination does not give one.
3. Fetch Budget lists the lines whose estimate exceeds the approved budget; such lines show in red
   (red now takes precedence over the "updated" highlight, and Est. Amount / Approved Budget are
   shown red and bold; the whole line is red, also on approved plans).
4. Planning Calendar: new Procurement Plan Update End Date (after the Review End Date, within the
   fiscal year), shown on the plan as "Update Until".

18.0.0.0.90 (13-NOV-2026) **TB-13430
==========================================================

1. New Procurement setting "Allow Current-Year Planning Calendar" (off by default). When on, the
   Planning Calendar dates may fall inside the fiscal year being planned (up to its end date),
   so an Annual Procurement Plan can be prepared for the current year.

18.0.0.0.91 (14-NOV-2026) **TB-13430
==========================================================
1. APP amendment: a line's Est. Amount cannot be lowered below the value already committed on
   purchase orders / contracts for that line and its earlier versions.

18.0.0.0.92 (27-NOV-2026) **TB-13430
==========================================================
1. Removed the Revisions smart button from the procurement plan form: it is now added by the revision module (Revision Config).

18.0.0.0.93 (03-DEC-2026) **TB-13430
==========================================================
1. Fetch Budget reads the approved budget for department (Tier 2) users too, so the over-budget check on Request Approval works for them.

18.0.0.0.94 (08-DEC-2026) **TB-13430
==========================================================
1. Translation: error messages (APP, consolidated APP, agreements, requisitions) and the cancel comment are now translatable (wrapped in _()).

18.0.0.0.95 (11-DEC-2026) **TB-13430
==========================================================
1. Fetch Pending from Previous Year: all previous-year approved plans, pick lines (unused only); a carried line is blocked in the old year until removed.
2. Consolidated Plan - Unit Submissions tab: dashboard (status cards, search, paging, refreshes when opened), reminders to pending units with a reminder log.
3. Plan lines: Budget Code kept when chosen (follows Sub-Category only when it changes); Fetch Budget lists lines with no matching budget and what to fix; Expense list falls back to the Category without a Sub-Category; segment pickers no Create; tidier column widths; line name instead of "Unnamed"; Plan Lines buttons evenly spaced; approved budget uses the newest approved distribution revision only (was counted once per old revision on lines with details).
