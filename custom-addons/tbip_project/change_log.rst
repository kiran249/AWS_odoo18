18.0.0.1.0 (21-MAY-2026) **TB-260004
==========================================================

1. Appearance of Project Code(label added)
2. Add Translation to character fields.
3. Include parent project relation for existing extended project.
4. Move classification to Sheet view.
5. Implemented substatus.

18.0.0.1.0 (25-MAY-2026) **TB-13430
==========================================================

1. Contract added into the project
2. Auto population of fields based on the contract were done.

18.0.0.1.1 (26-MAY-2026) **TB-13430
==========================================================

1. Enhanced auto-populate from contract: cost estimate, dates, implementing agency, funding agency, contract reference (scm.p06).
2. Fixed duplicate _onchange_is_contract_enabled that was preventing full field clearing.
3. contract_ref made immutable (readonly) once set from linked contract.
4. Clearing all contract-derived fields when contract linkage is disabled.

18.0.0.1.2 (27-MAY-2026) **TB-260004
==========================================================

POLISHING & FINE TUNING
1. Project list view as default view.
2. Domain on Procurement plan field of project model.
3. Made Has a parent field invisible based on the values in project category relational field.
4. Add hooks to bring project model in sub status model.
5. Project code was made to blank when some project record is approved as inactive. Now the project code is also available
    if the record is inactive.
6. Added a compute method for fetching value to available budget balance field but its commented and waiting for the works to be done in budget.

18.0.0.1.3 (29-MAY-2026) **TB-13430
==========================================================

1. Final Project Cost – Calculated automatically from the linked contracts.
    The system sums the Total Amount of all Purchase Orders associated with the selected contracts.
2. Financial Approval (In-Year) and First Year Amount – These fields remain manual. 
    Enter the values based on the approved procurement plan this is i think pending 
3. Procurement Title – Automatically populated from the first contract added to the project. 
    If additional contracts are added later, the title will not be overwritten, as it is used for tracking purposes only.

18.0.0.1.4 (16-JUNE-2026) **TB-13430
==========================================================

1. Geo location drop downs Province → District → Sub-district → Village.

18.0.0.1.5 (17-JUNE-2026) **TB-13430
==========================================================

1. Year wise project breakdown restriction based on open and clossing dates in the projects.
2. Assets category linkage and domain filtering and hidding the setting tab.

18.0.0.1.6 (17-JUNE-2026) **TB-13430
==========================================================

1. Fixing a depends issue

18.0.0.1.7 (22-JUNE-2026) **TB-13430
==========================================================

1. Project Size field changed from hardcoded Selection to configurable Many2one (project.size model) 
   they can now be set in Configuration.

18.0.0.1.8 (26-JUNE-2026) **SB
==========================================================

1. Added tbip_purchase_extension in manifest.py   

18.0.0.1.9 (29-JUNE-2026) **TB-13430
==========================================================

1. Added Ad Hoc Project flag and link to the procurement plan line.
2. Auto-detect In-Year vs Multi-Year from project dates.
3. Enforced mandatory year-wise breakdown.

18.0.0.1.10 (02-JULY-2026) **TB-13430
==========================================================

1. When a project's segments/amount (or year-wise breakdown) change, linked draft procurement plan lines are flagged for review so the plan can be refreshed.

18.0.0.1.11 (07-JULY-2026) **TB-13430
==========================================================

1. Added "Get Budget" to fetch Available Budget Balance from the approved budget distribution.
2. Funding Ratio amount and percentage now recalculate automatically based on Total Cost Estimate.
3. Auto-mapped project segments to the Analytic tab and set the project analytic account on approval.

18.0.0.1.12 (08-JULY-2026) **TB-13430
==========================================================

1. Added a read-only Budget Combinations table in the Analytic tab, generated and updated automatically from project and funding details.
2. Fetch Balance now updates Available Budget without rebuilding the combinations table, while funding amounts recalculate automatically.
3. Available Budget now uses an exact per-plan combination match, ensuring only matching budget combinations return a balance.
4. Added a Select Combination button on Annual Procurement Plan lines to import unused project budget combinations into plan lines, including support for Ad Hoc Projects.

18.0.0.1.13 (09-JULY-2026) **TB-13430
==========================================================

1. Fixed Select Combination validation errors caused by the hidden combination_id field when applying selections.
2. Fetch Balance now rebuilds missing Budget Combinations, ensuring the Project (Segment 6) is populated for older approved projects.
3. Select Combination no longer overwrites existing plan lines; only empty lines are populated, and remaining combinations create new lines.
4. Added a clear "No more combinations" message when all project combinations have already been added to the plan.
5. Ad Hoc Project links are now copied to all plan lines created from selected project combinations.
6. Project code generation now skips existing reference codes, preventing duplicate reference errors after database restore/import.
18.0.0.1.14 (10-JULY-2026) **TB-13430
==========================================================

1. Project budget matching (Fetch Balance / Budget Combinations) now uses the same position-independent segments + budget-code match as the procurement plan lines (Organization + Source of Fund mandatory, Program/Geo matched when set), instead of the stricter per-analytic-plan equality that depended on company plan config - fixes the project budget check returning 0 when segments and budget code actually match.

18.0.0.1.15 (15-JULY-2026) **TB-13430
==========================================================

1. Creating a project from a Contract now auto-populates the project: Enable Contract is set, the origin contract is linked, Organization is pulled from the contract, and Total Cost Estimate is filled from the contract's product-lines total (plus title, type and dates). Only runs when a contract is linked - the normal project creation flow is unchanged. Segment combinations are not pulled (the project segment is written back to the contract on approval).

18.0.0.1.16 (18-JULY-2026) **SB
==========================================================

1. Added new constrain method for Opening and Closing Date according to fiscl_year

18.0.0.1.17 (19-JULY-2026) **TB-13430
==========================================================

1. Project Ordonator is now derived from the selected Organization's analytic account (inherits from parent if applicable) and remains editable.
2. Multi-year projects now create Budget Combinations per fiscal year; in-year projects remain unchanged.
3. Added Fiscal Year to Budget Combinations and displayed it in the combinations table and Select Combination picker.
4. Select Combination in the Annual Procurement Plan now filters combinations by the plan's fiscal year.
5. Fetch Balance now matches budget distributions only within the same fiscal year.

18.0.0.1.18 (20-JULY-2026) **TB-13430
==========================================================

1. Select Combination now carries the plan line's Project Code to pulled lines and resolves projects using the new Project Code field.
2. Removed the Ad Hoc Project option from the project form and deprecated the unused ad-hoc Segment 6 write-back logic.

18.0.0.1.19 (20-JULY-2026) **SB
==========================================================

1. Changed field string for project_type_output_id from Type Output -- Project Output
2. Added domain for sgement1
3. Updated view to add widget for monetary fields and hide Fetch Balance Button
4. Select Combination writes each combination value into the segment slot the company config assigns to that role (org/program/geo/source/project), 
   not hardcoded segment numbers - fixes values landing in the wrong segment on non-default segment layouts.

18.0.0.1.20 (21-JULY-2026) **SB
==========================================================

1. Added CSS file for adding width to select combination button

18.0.0.1.21 (21-JULY-2026) **TB-260004
==========================================================

1. Added domain in budget code in project model

18.0.0.1.22 (24-AUG-2026) **TB-13430
==========================================================

1. Added Location Type (Single / Multiple) to the Assets & Location tab.
2. Single keeps the breakdown as one read-only 100% row mirroring the Physical Project Location.
3. Multiple makes it editable and the header location becomes the default used for the Geo-Location segment.
4. Fixed project duplication failing with "A Multi-Year project requires at least one Year-wise Breakdown line" -
   Year-wise Breakdown, Funding Ratios and Beneficiary Location Breakdown lines are now carried onto the copy.
5. Contracts are no longer copied to a duplicated project, which previously failed the check that a contract may
   only be linked to one project.
6. Added a Closed sub status for projects, contributed from tbip_project rather than tbip_base, and offered on
   projects only.

18.0.0.1.23 (25-AUG-2026) **SB
==========================================================

1. Added New field in project for pending payments and corresponding compute method for the field
2. Changed field attribute store=True for 'payment_made' 

18.0.0.1.24 (25-AUG-2026) **TB-13430
==========================================================

1. Added optional Parent Project support for approved projects with loop/self-parent validation.
2. Parent Project is controlled by Has Parent Project and hidden for New projects.
3. Extension/Expansion projects without a parent show a warning only.
4. Added a Parent Project smart button.
5. Updated Vendor Bills and Payments smart buttons with improved counts and standard stat widgets.
6. Billed/paid amounts remain based on posted bills, with unposted bills indicated separately.
7. Added a stored capital Project link on bill lines so billed, paid and pending amounts stay current once stored.

18.0.0.1.25 (25-AUG-2026) **TB-13430
==========================================================

1. Removed the tbip_account_asset_management dependency.
2. Asset Catgory, Asset Sub-Category and Asset ID are commented out along with their domains and onchanges.
3. Dropped the asset colunms from project_project so tbip_account_asset_management is no longer
   referenced by a foreign key, added a migration so that we can be able to uninstal it.

18.0.0.1.26 (14-SEP-2026) **SB
==========================================================
1. Added new method to check pending Bills and Payments while closing the Project

18.0.0.1.27 (06-OCT-2026) **SB
==========================================================
1. Updated _onchange_department_id() for contract auto updation while creating from contract

18.0.0.1.28 (13-OCT-2026) **SB
==========================================================
1. Added new field is_extra_budgetary in Class ProjectProjectIfmis
2. Updated the Project views
3. Updated _generate_project_code() to add fiscal year in reference code 

18.0.0.1.29 (14-OCT-2026) **TB-13430
==========================================================

1. Added a financial summary to the Financial Details tab showing Cost, Billed, 
   Paid and Pending with completion rings and a progress bar.

18.0.0.1.30 (19-OCT-2026) **TB-13430
==========================================================

1. Financial summary percentages are all measured against the cost base, so Pending matches the progress bar.
2. Moved the Analytic tab to the end of the project tabs.
3. When a project is Is Off-Budget, Funding Source offers only analytic accounts flagged Off Budget.
4. Added an Off Budget column and filter to the analytic account list, for tagging funding sources in bulk.

18.0.0.1.31 (23-OCT-2026) **TB-13430
==========================================================

1. Added Approval Year beside Administrative Approval Number.
2. The approved project code, and so the project analytic segment, now carries the
   approval year instead of the fiscal year. Codes already issued are unchanged.

18.0.0.1.32 (26-OCT-2026) **TB-13430
==========================================================

1. Physical Project Location is hidden in Multiple Locations mode. The Geo-Location
   segment comes from the breakdown row flagged Budget; with no row flagged the
   breakdown is informational and no segment is taken from it.
2. Opening Date can no longer be earlier than the Approval Year.
3. Procurement Plan Reference is read-only and derived from the plan lines that
   reference the project, so it cannot name a plan that no longer points at it.
4. Added Funding Agency under Funding, shown when the project is Off-Budget.
5. Project Beneficiaries moved from Classification to the Location tab, beside the geo fields.
6. Select Combination on a plan line appears only once a Source Project is chosen, and no
   longer overlaps the Organization column.


18.0.0.1.33 (04-NOV-2026) **TB-13430
==========================================================

1. Program Code / ID only offers programs that are open for entries; blocked programs can no longer
   be selected. Projects can be searched by name or Project Code.

18.0.0.1.34 (10-NOV-2026) **TB-13430
==========================================================
1. Removed duplicate Funding Agency on the header.
2. Multiple locations: beneficiaries per location line.
3. Budget Codes table (percentage split) replaces the single Budget Code; combinations per source and code.
4. Approval Year replaced by Approval Date.
5. Milestones copied from linked contracts; removed when a contract is unlinked.

18.0.0.1.35 (11-NOV-2026) **TB-13430
==========================================================
1. Off-budget projects: Payment Type (Treasury / Donor).

18.0.0.1.36 (14-NOV-2026) **TB-13430
==========================================================
1. Budget combinations with multiple locations: split across all locations by percentage; a row ticked as Budget location takes 100%.
2. Total Cost Estimate cannot be negative.
3. Customer field hidden on the project form and list.
4. Multiple funding sources: currency, amount in that currency and rate per line 

18.0.0.1.37 (14-NOV-2026) **TB-13430
==========================================================
1. Closed projects: Arrears Cost (typed in) and Total Actual Cost (Billed + Arrears) in Financial Details.

18.0.0.1.38 (07-DEC-2026) **TB-13430
==========================================================
1. Project revision (Revision Request): approving no longer fails with "overlap in the Beneficiary Location Breakdown" - the single-location row was being created twice on the revision copy.

18.0.0.1.39 (08-DEC-2026) **TB-13430
==========================================================
1. Translation: error messages and the Department Required warning are now translatable (wrapped in _()), so Translation Tasks picks them up for Lao.

18.0.0.1.40 (09-DEC-2026) **TB-13430
==========================================================
1. Project segment codes per Project Planning (Aug-2026): Category 1 New Asset / Scheme, 2 Extension, 3 Expansion, 4 Repair / Maintenance (one category), 5 Ongoing / Migrated; Nature 1 Capital, 2 Non-Capital, 
   3 Hybrid, 4 Other; "Project Output" renamed Type of Project and filtered by Nature (Capital types for Capital, Non-Capital types for Non-Capital, any for Hybrid / Other); the In-Year / Multi-Year field is now labelled Project Duration.
2. Arrears Cost: Billed + Arrears cannot be more than the Total Cost Estimate (was an Automation Rule, now in code).

18.0.0.1.41 (11-DEC-2026) **TB-13430
==========================================================
Select Combination: one tick per row (the extra row selector is hidden).
