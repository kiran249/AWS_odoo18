
18.0.0.1 (18-MAY-2026) **TB-260004
==========================================================

1. IFMIS Project Tier Validation module created for extend
    the functionality of project to support a tier validation process.

18.0.0.1 (18-MAY-2026) **TB-13430
==========================================================

1. Implemented code for validation checking

18.0.0.2 (22-MAY-2026) **TB-260004
==========================================================

1. Bugfixed in approval history table
2. Implemented Sub status and sub status based Project code visibility and analytic account block entry.

18.0.0.3 (29-MAY-2026) **TB-13430
==========================================================

1. Reject Action – When a project is rejected in TBIP Project Tier Validation, the project's Sub Status is automatically updated to Suspended.

18.0.0.5 (17-JUNE-2026) **TB-13430
==========================================================

1. Removed mandatory validation for Procurement Plan Reference and relaxed the Opening Date constraint to allow past dates.

18.0.0.5 (18-JUNE-2026) **TB-13430
==========================================================

1. Request approval issue caused by assets

18.0.0.6 (22-JUNE-2026) **TB-13430
==========================================================

1. Removed mandatory validation for Non-Duplicity Certificate Acknowledged field.
2. Year-Wise Cost Breakdown total validation relaxed from must-equal to must-not-exceed Total Cost Estimate.
3. Added validation: Project Milestones total payment amount must not exceed Total Cost Estimate.

18.0.0.7 (29-JUNE-2026) **TB-13430
==========================================================

1. On project approval, write the generated analytic account back to the
   originating procurement plan line's Segment 6.
2. Auto-submit draft Ad Hoc Projects on final plan approval.
3. Made Physical Project Location optional.

18.0.0.8 (01-JULY-2026) **TB-13430
==========================================================

1. On project approval, write the (adjusted) amount and Segment 6 back to the plan line and trigger consolidation.
2. On project rejection, set the plan line estimate to 0 and trigger consolidation.

18.0.0.9 (03-JULY-2026) **TB-13430
==========================================================

1. On project submission, block if the Opening Date is in the past (SCM.P05.3).
2. On project submission, block if the Total Cost Estimate is not greater than zero (SCM.P05.4).

18.0.0.10 (07-JULY-2026) **TB-13430
==========================================================

1. Added a read-only Budget Combinations table in the Analytic tab, generated automatically from project and funding details.
2. Fetch Balance now updates Available Budget without rebuilding the combinations table.
3. Available Budget now uses an exact budget combination match for accurate balance retrieval.
4. Added a Select Combination button to import unused project budget combinations into Annual Procurement Plan lines, including Ad Hoc Projects.

18.0.0.11 (08-JULY-2026) **TB-13430
==========================================================

1. Ad Hoc write-back now also updates the plan line's Remaining Balance (estimate - PO amount).

18.0.0.12 (09-JULY-2026) **TB-13430
==========================================================

1. On project approval, the project's Budget Combinations are now rebuilt so the Project (Segment 6 / analytic account)
   column is filled in - previously it stayed blank when the analytic account already existed, so combinations pulled onto the APP came in without a Project.

18.0.0.13 (19-JULY-2026) **TB-13430
==========================================================

1. Request approval validation updated: Procurement Title, Implementing Agency, Sub-Plan Classification, Procurement Classification, and Procurement Item Classification are no longer mandatory.

18.0.0.14 (20-JULY-2026) **TB-13430
==========================================================

1. Removed the ad-hoc Segment 6 write-back on project approval; the plan now uses approved projects directly, eliminating the need for write-back.

18.0.0.15 (25-AUG-2026) **TB-13430
==========================================================

1. Approval archives a project only for Inactive, Suspended and Blacklisted sub statuses.
2. Closed no longer archives the project. It finalises it and keeps its sub status.

18.0.0.16 (28-AUG-2026) **SB
==========================================================

1. Removed all asset_management OCA module dependencies 

18.0.0.17 (14-SEP-2026) **SB
==========================================================

1. Updated request_validation method to check pending Bills and Payments 

18.0.0.18 (19-OCT-2026) **TB-13430
==========================================================

1. Opening Date can now be in the past, so projects already under way can be registered.

18.0.0.19 (26-OCT-2026) **TB-13430
==========================================================

1. Budget Code is no longer required to submit a project for approval.

18.0.0.20 (11-NOV-2026) **TB-13430
==========================================================
1. Final approver can edit Total Cost Estimate and Year-Wise Cost Breakdown while reviewing.

18.0.0.21 (11-NOV-2026) **TB-13430
==========================================================
1. Year-Wise Cost Breakdown: the year total must equal the Total Cost Estimate and each fiscal year can be entered only once.
   Checked on save, on request and on approval.

18.0.0.22 (14-NOV-2026) **TB-13430
==========================================================
1. Request Approval checks beneficiaries on each location line.

18.0.0.23 (14-NOV-2026) **TB-13430
==========================================================
1. Project approval uses only the tier definitions of the project's Organization (or its nearest parent that has them).

18.0.0.24 (14-NOV-2026) **TB-13430
==========================================================
1. Request Approval / Restart Approval no longer shown twice on the project form.
