18.0.0.1.0 (25-MAY-2026) **TB-260004
==========================================================
1. Added two fields for supporting project model.
2. Added a view code for the fields above.
3. Module from  ZestyBeanz Technologies

18.0.0.1.1 (26-MAY-2026) **TB-13430
==========================================================
1. Added linked_project_id and project_count computed fields on purchase.order.
2. Added action_create_project and action_view_linked_project methods (scm.p06).
3. Added _sync_project_from_po to push po changes to the linked draft project.
4. Added "create project" / "capital project" smart button on purchase order form.
5. write() override to sync procurement_title, project_type, dates to linked project.

18.0.0.1.2 (27-MAY-2026) **TB-260004
==========================================================
2. Renamed and hided project field in PO.

18.0.0.1.3 (02-JUN-2026) **SR-ZB
==========================================================
Organization required field


18.0.0.1.4 (16-June-2026) **TB-210046
==========================================================
Update Change log with module source

18.0.0.1.5 (26-June-2026) **SB
==========================================================
* Changed Sequence Code in Data field
* Updated create and write method for sequence generation
* Added new child model purchase.order.procurement.line in purchase_order py file 
* Added access to the corresponding model
* New Fields in  purchase.order
* Updated Views
* Validations on procurement plan line and purchase order line 

18.0.0.1.6 (29-June-2026) **SB
==========================================================
* Added New Button in Purchase Order Line
* Tolerance justification management
* Authorization Document Management

18.0.0.1.7 (03-JULY-2026) **TB-13430
==========================================================
* Enforce the vendor eligibility filter (Approved + Active sub-status) in Python
  via a res.partner.name_search override scoped to supplier search mode, so it
  applies to the Vendor field regardless of view arch / inheritance ordering
  (SCM.P03.5).

18.0.0.1.8 (03-JULY-2026) **TB-13430
==========================================================
* Vendor picker (supplier mode) now lists only real vendors (supplier_rank > 0)
  that are Approved with an Active sub-status; internal users/employee contacts
  are excluded (SCM.P03.5).
* Kept the filter on res.partner.name_search (NOT a global _search override): a
  _search hook re-enters during res.users context_get and record-rule checks,
  causing recursion crashes and spurious "no read access" errors.

18.0.0.1.9 (08-July-2026) **SB
==========================================================
* Added new method to update purchase amount and remaining balance in procurement plan line 
* Updated Create and Write for recalling the same method
 
 18.0.0.1.10 (14-July-2026) **SB
==========================================================
* New model purchase.order.cancellation for saving cancellation history
* Added new wizard model purchase.order.cancellation.wizard
* Added new fields and a page in Purchase Order to display Contract/Bid details
* Updated the PO view to call the segments from the form view to orderline
* Updated purchase_order_line write() method to create analytic items 

 18.0.0.1.11 (15-July-2026) **SB
==========================================================
* Seperate Menus for Purchase Order and Contract
* Updated View based on Contract and PO
* Added new field fiscl_year in orderline
* Added new method in account_analytic_plan for passing new domain to analytic_distribution_widget
* Patched recordProps method to restrict allowed organization in analytic_distribution_widget

18.0.0.1.12 (15-July-2026) **TB-13430
==========================================================
1. Create Project / Capital Project smart button shows only on Contracts (document_type='contract'), never on a plain PO. 

18.0.0.1.13 (16-July-2026) **SB
==========================================================
1. Added new field in purchase_order_line and updated the view
2. Updated product field domain

==========================================================
1. Added cancellation feture with the help of substatus and implmented ribbon for cancelled orders.

18.0.0.1.15 (18-July-2026) **SB
==========================================================
1. Added budget balance and remaining balance validations
2. added new method to reverse encumbrance

18.0.0.1.16 (20-July-2026) **SB
==========================================================
1. Updated remaining balance constrain in PO
2. Updated Create, Write method in PO line

18.0.0.1.17 (21-July-2026) **SB
==========================================================
1. Added partner_id domain in PO

18.0.0.1.18 (21-July-2026) **SB
==========================================================
1. Updated Tolerance Justification validation and button visibility
2. Added tracking for fields
3. Added widget="monetary" for all monetary fields

18.0.0.1.19 (22-July-2026) **SB
==========================================================
1. Updated views and budget computation

18.0.0.1.20 (22-July-2026) **SB
==========================================================
1. Cancel button issue fix 

18.0.0.1.21 (23-July-2026) **SB
==========================================================
1. Budget Compute fix 

18.0.0.1.22 (23-July-2026) **SB
==========================================================
1. Added new field in PO
2. Added validation for the same field with respect to total amount

18.0.0.1.23 (24-July-2026) **SB
==========================================================
1. Updated budget fetching method
2. Updated cancellation request method

18.0.0.1.24 (25-July-2026) **TB-13430
==========================================================
1. Segment columns follow the Organization's Active Segments (non-active hidden).
2. Selecting a Procurement Line/Product auto-fills all segments (incl. Source of Fund).
3. Budget check matches Budget Code + all segments (1-10) exactly against the budget.
4. Analytic Distribution auto-summarizes the line's segments.
5. Procurement Plans tab shows the config-driven Project segment.
6. Fixed Order Lines view crash (get_views now returns the view result).
7. Encumbrance reversal now uses the PO start date so it nets out against the encumbrance.

18.0.0.1.25 (28-JULY-2026) **TB-13430
==========================================================
1. Encumbrance items stamp each segment to its correct plan column (config-driven).
2. Encumbrance reversal on cancel no longer gated by budget-control flag.
3. Migration re-stamps existing encumbrance items into the correct columns - to be removed on next version

18.0.0.1.26 (28-JULY-2026) **TB-13430
==========================================================
1. Removed the one-time encumbrance re-stamp migration (already applied where needed).

18.0.0.1.27 (04-AUGUST-2026) **SB
==========================================================
1. Added new field in res_config_settings to set threshold value
2. Updated analytic creation method
3. Updated analytic reversal method

18.0.0.1.28 (05-AUGUST-2026) **SB
==========================================================
1. Added new get_view method in account_analytic_line to make the segment fields readonly
2. Updated res_config_settings views for threshold value
3. Updated threshold validation method to satisfy currency conversion

18.0.0.1.29 (14-AUGUST-2026) **SB
==========================================================
1. Removed Allocated Budget calculation from Po orderline
2. Removed Analytic creation from orderline incase of in_year
3. Updated validation methods for orderline total
4. Updated PO form view

18.0.0.1.30 (14-AUGUST-2026) **SB
==========================================================
1. Vendor Bills cancellation on  Contract/PO cancellation(Analytic items get deleted on Bill Cancellation)

18.0.0.1.31 (20-Aug-2026) **TB-210053
==========================================================
1. Added Start date validation on choosing previous dates
2. Contract Technical Data Capture like IP address of user while creating record

18.0.0.1.32 (06-Oct-2026) **SB
==========================================================
1. Fixed issue regarding debug Data menu
2. Updated write() for confirming the PO/contract while approving
3. Updated action_create_project() to pass milestones lines from Contract to Project

18.0.0.1.33 (23-Oct-2026) **SB
==========================================================
1. Updated _reverse_encumbrance_from_po(),button_cancel() and write() to handle Cancellation/Termination
2. Updated write() for handling record status and analytic items
3. Added new fields in AccountAnalyticLine class 
4. Inherited  class to add new values in sub_status type
5. Updated  class to handle Cancellation/Termination
6. Updated PO/contract views

18.0.0.1.34 (23-Oct-2026) **SB
==========================================================
1. Updated _check_budget_balance() to deployment issue

18.0.0.1.35 (27-Oct-2026) **SB
==========================================================
1. Added _check_contract_amount_positive() in purchase.order

18.0.0.1.36 (06-NOV-2026) **TB-13430
==========================================================
1. Contract / PO lines: "Select Budget Line" pop-up lists the approved allocated budget lines for the
   line's fiscal year and the order's organisation (and its child units), with segments, budget code,
   allocated amount and balance; ticking one fills the line's segments and budget code. Hidden on
   contract lines that come from a procurement plan.

18.0.0.1.37 (09-NOV-2026) **SB
==========================================================
1. Updated write() in PurchaseOrder class to keep approval reject flow and currency conversion issue

18.0.0.1.38 (16-NOV-2026) **SB
==========================================================
1. Updated budget checking with org hierarchy

18.0.0.1.39 (17-NOV-2026) **TB-13430
==========================================================
1. Revising a PO / contract cancels the old one and releases its remaining commitment; billed amounts stay.
2. A PO with bills or receipts cannot be revised; a revised order cannot be restored.
3. Revisions smart button on the PO / contract form, listing all versions.

18.0.0.1.40 (18-NOV-2026) **SB
==========================================================
1. Updated commitment reversal method

18.0.0.1.41 (24-NOV-2026) **SB
==========================================================
1. Updated procurement_line_ids attributes with copy=True

18.0.0.1.42 (27-NOV-2026) **TB-13430
==========================================================
1. Removed the Revisions smart button from the purchase order / contract form: it is now added by the revision module (Revision Config).

18.0.0.1.43 (11-DEC-2026) **TB-13430
==========================================================
1. New Cancel button on a draft PO / contract that was never submitted for approval: cancels it directly (it can then be deleted). Previously a draft could not be cancelled or deleted - cancelling ran the submit checks (e.g. "cannot be submitted for approval without payment milestones"). Submitted / approved orders still go through the cancellation request approval.
2. A cancelled PO / contract can now be deleted: its Authorization Documents are deleted with it (before, the document guard refused with "You cannot delete documents while the record is in 'cancel' state"). Deleting a single document from a cancelled order is still blocked.
