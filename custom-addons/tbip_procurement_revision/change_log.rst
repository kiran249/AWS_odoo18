18.0.0.3 (12-June-2026) **TB-13430
==========================================================

1. create_revision override performs budget ceiling check against
   budget.distribution.t1.line before allowing revision creation.
2. copy_revision_with_context fetches live approved_budget_amount from
   budget.distribution.t1.line at revision creation time; falls back to stored
   value if no T1 line found. Sets is_carried_over = True on all copied lines.
3. View procurement_plan.xml:
   - Added New Revision of Plan button in header visible only when state is
     approved and is_fiscal_year_budget_approved is True.
   - Overrode line_ids readonly to remove budget_approved condition so
     revision drafts remain editable.
   - Added is_carried_over as invisible column in line list.
   - Segment columns segment2 to segment10, category, sub-category and
     description set to readonly for carried-over lines only.

18.0.0.4 (22-JUNE-2026) **TB-13430
==========================================================

1. Added action_approve override to trigger create_revision() for cancelled procurement plans 
   revision logic now lives entirely within this module.

18.0.0.5 (03-JULY-2026) **TB-13430
==========================================================

1. Fixed "Unknown field current_revision_id" crash when opening the Revisions
   view: filter revisions with a server-side domain instead of a
   search_default on a field the procurement plan search view does not declare.

18.0.0.6 (06-JULY-2026) **TB-13430
==========================================================

1. On creating a new revision, the previous revision is now set to
   Cancelled in addition to being archived.
2. Restoring an archived revision returns it to Approved (and marks any
   conflicting active revision it displaces as Cancelled).
18.0.0.7 (07-JULY-2026) **TB-13430
==========================================================

1. Revision copy now carries the product-detail (L2) segments and budget code,
   since these are independently selectable/overridable per level.

18.0.0.8 (09-JULY-2026) **TB-13430
==========================================================

1. Revision budget validation now uses the line's Approved Budget and refreshes values before checking, preventing false budget-ceiling errors.
2. Superseded revisions are now marked as Cancelled with the Cancel sub-status for better clarity.
3. Restored revisions now return to Draft with the appropriate Edit sub-status instead of being restored directly to Approved.
4. Added a banner on cancelled/superseded revisions to guide users to the Restore action.
5. Revision numbers are now generated from the highest existing revision in the lineage, preventing duplicate revision numbers.
6. Restoring a revision now updates the entire revision lineage, making the restored record the active version while archiving the previously active revision.