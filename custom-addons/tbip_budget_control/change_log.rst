
18.0.0.1.13 (25-March-2026) **
==========================================================
A Tire Type model and its view and its reference in analatic account


18.0.0.1.15 (25-March-2026) **
==========================================================
Added tier type and budget ceiling model.Also added fetch accounts and child account feature in resource envelope.


18.0.0.1.16 (26-March-2026) **
==========================================================
Added loading of parent, child accounts and computation for amount fields in resource envelope.

18.0.0.1.17 (26-March-2026) **TB-260004
==========================================================
Added computed fields in budget planning and chapter_type field in account chapter model.


18.0.0.1.18 (26-March-2026) **TB-260004
==========================================================
Corrected the computed fields (Income, expense, debt and Balance) in budget planning.
So that from this version onwards the total of these fields will be the final value
(sum of manual inputs).


18.0.0.1.19 (27-March-2026) **GP-ZB
==========================================================
Added functionality in load accounts in resource envelope to fetch actual and approved values from journal entries and budget based on fiscal year.


 18.0.0.1.20 (30-March-2026) **MS-ZB
==========================================================
Budget Ceiling model changes

18.0.0.1.21 (30-March-2026) **TB-260003
==========================================================
Added budget content field in budget planning.

18.0.0.1.22 (30-March-2026) **TB-260004
==========================================================
1. Adjusted the computed fields (UI appearance modified) in the Resource envelope page in budget planning.


18.0.0.1.23 (30-March-2026) **SR-ZB
==========================================================
 Copy resource envelope from previous budget planning

 18.0.0.1.24 (30-March-2026) **SR-ZB
==========================================================
 Add new Contingency Provision field

 18.0.0.1.25 (31-March-2026) **JA-ZB
==========================================================
 Import/Export Template for Resource Envelopment in Budget Planning

18.0.0.1.26-1 (31-March-2026) **TB-260004
==========================================================
1. Change in Account Group Type, Fields rename

18.0.0.1.26-2 (31-March-2026) **TB-260003
==========================================================
1. Change in Total Computation Logic (budget_planning model)


18.0.0.1.26-3 (31-March-2026) **GP-ZB
==========================================================
Changed the computations of actual, approved and projcted amounts in planning line.

18.0.0.1.27 (31-March-2026) **GP-ZB
==========================================================
Added the missed copy from previous planning button n and import export button in planning.


18.0.0.1.28 (01-April-2026) **GP-ZB
==========================================================
Added the missing contigency provision field in planning.

18.0.0.1.29 (01-April-2026) **GP-ZB
==========================================================
Added a recursive logic for computation  for planned and projected amount fields in planning lines.

18.0.0.1.30 (02-April-2026) **JA-ZB,GP-ZB
==========================================================
1.Added state field in budget planning model, and controlled the visibility of the buttons in it - JA-ZB
2.Moved the top most parent account which has no group in planning list to bottom of the line, when loading child accounts- GP-ZB
3.Passed the budget content data also when copy previous year planning is trigerred.-GP-ZB


18.0.0.1.31 (06-April-2026) **TB-260004,GP-ZB,JA-ZB
==========================================================
1.Added Authorized docs one2many and inherited the mixin model - TB-260004
2.Added FY+1, and FY+2 for all main form view fields and changed the computations also. -GP-ZB
3.Changes in excel import/export- JA-ZB


18.0.0.1.32 (06-April-2026) **GP-ZB
==========================================================
1.Changed the alignments of deficit threshold, debt limit and contigency provison in main form view.
2.Added active boolean field in budget planning model.

18.0.0.1.33 (06-April-2026) ****TB-260004
==========================================================
1. Adding the validaity field in One2many authorization docs in notebook page in
budget planning model.

18.0.0.1.34 (07-April-2026) **SR-ZB
==========================================================
1.ceiling content
2.domain for organisation in celiling details
3.planned amount validation,remaining amount
4.load inport export in ceiling details
5.rec name change
6.same segment import restrict 

18.0.0.1.35 (08-April-2026) **SR-ZB,JA-ZB,GP-ZB
==========================================================
1.Ceiling report.
2.Seperate app like menu for budget
3.Details for ceiling
4.xlsx report for ceiling
5.New logic for fetch resource envelope in ceiling line.

18.0.0.1.36 (09-April-2026) **SR-ZB, JA-ZB
==========================================================
1. refresh issue solved
2. calculation of disaggregated amount for ceiling xlsx report fixed

18.0.0.1.37 (10-April-2026) **JA-ZB
==========================================================
Changed the computation of ceiling xlsx report.

18.0.0.1.38 (10-April-2026) **JA-ZB
==========================================================
1. Added new field in account show in net re.
2. Modified the load account condition in planning - accounts ith show in re true will be loaded
3. Created a new model strategic ceiling 
4. Fetched the ceiling lines from strategic ceiling


18.0.0.1.39 (11-April-2026) **MS-ZB
==========================================================
Dynamic labels for strategic ceiling and ceiling fields, RE and Net RE corrections

18.0.0.1.40 (11-April-2026) **MS-ZB
==========================================================
Constrain for ceiling line details

18.0.0.1.41 (11-April-2026) **MS-ZB
==========================================================
Macro Indicator, Ceiling model changes

18.0.0.1.42 (13-April-2026) **GP-ZB
==========================================================
Added new model budget type.
Added budget type m2o to planning ,aslo addded functionality to load accounts as well.
Changed the contigency monetary field to float ,with widget percentage.

18.0.0.1.43 (13-April-2026) **GP-ZB
==========================================================
Added remarks field in planning line
Made account id in planning line as optional hide
Added grup and sub group as onchange of account

18.0.0.1.44 (14-April-2026) **GP-ZB
==========================================================
Added segment and segment control,summary fields in budget type.
Added functionality in load acounts to fetch acutal amount based on budget type.

18.0.0.1.45 (14-April-2026) **MS-ZB
==========================================================
Added New fields in Planning (computations)

18.0.0.1.46 (14-April-2026) **MS-ZB,GP-ZB
==========================================================
*Fetched approved amount value in planning line based on budget type new logic.
*Added new Gross,Contigency Amt,debt payments and other computed fields in planning

18.0.0.1.47 (14-April-2026) **MS-ZB,GP-ZB
==========================================================
*Arranged the fields in planning to new tab Net resource envelope.
*Added sequence in budget type.
*Added grouping based on budget type.
*In load accounts functionality fetched the accounts based on sub groups.
*In account groups, removed debt recepts new and debt receipts running,instaed gave as debt receipts.


18.0.0.1.48 (14-April-2026) **GP-ZB
==========================================================
Added abs for all computations
Changed the formula for gross re and net re

18.0.0.1.49 (15-April-2026) **MS-ZB
==========================================================
Strategic Ceiling model developments

- Added new fields for strategic ceiling calculations
- Improved performance for ceiling line fetching


18.0.0.1.50 (15-April-2026) **TB-260003
==========================================================
Expenditure totals now always display absolute (positive) values.
Planned amount fields on expenditure lines are now editable.
Added line-level validation: Tier1 Central + Local cannot exceed planned/projected amount, with excess shown in error.
Added parent-level validation: sum of expenditure lines cannot exceed available amount, with excess shown in error.
Added variance fields on expenditure lines and parent to track unallocated budget in real time.
Added widget moentary for all the monetary fields in this module.

18.0.0.1.51 (15-April-2026) **TB-260003
==========================================================
Added variance fields at line level (planned vs tier allocations) and parent level (available vs total allocations).
Added computed Deviation Limit (%) as reserve/available ratio and editable Approved Deviation Limit (%).
Approved Deviation validated to not exceed Deviation Limit or 100%.

18.0.0.1.52 (16-April-2026) **TB-260003
==========================================================
Bug fix - on button click of action_fetch_expenditure_from_re, 
Error - ValueError: Wrong value for budget.strategic.ceiling.line.expenditure.ceiling_type: 'centrally_managed_expenses'

18.0.0.1.53 (16-April-2026) **SR-ZB
==========================================================
Organization sector and its tab in strategic ceiling and anlatic account

18.0.0.1.54 (16-April-2026) **MS-ZB
==========================================================
Budget Ceiling Tier1 and Tier2 introduced

18.0.0.1.55 (16-April-2026) **MS-ZB,GP-ZB
==========================================================
Tier2 Ceiling Changes
- Introduced new fields for Tier2 ceiling calculations
- Improved performance for Tier2 ceiling line fetching
- Made corrections in budget preparation views.



18.0.0.1.56 (16-April-2026) **GP-ZB
==========================================================
Corrected few conditions in action fetch revenue from re in strategic ceiling.


18.0.0.1.57 (16-April-2026) **MS-ZB
==========================================================
Budget ceiling tier 2 and preparation changes.

18.0.0.1.58 (16-April-2026) **MS-ZB
==========================================================
in action_fetch_expenditure_from_re function instead of computing its directly taken from net values.

18.0.0.1.59 (16-April-2026) **TB-260003
==========================================================
in action_fetch_expenditure_from_re function instead of computing its directly taken from net values. - Updated in latest module.

18.0.0.1.60 (16-April-2026) **TB-260003
==========================================================
1. Bug -fix - in action_fetch_expenditure_from_re function instead of computing its directly taken from net values. 
2. added sum total attr for budget.ceiling.tier1 model one2many fields

18.0.0.1.61 (16-April-2026) **GP-ZB
==========================================================
Added balance for tier 1 ceiling.
Added variance calculation also

18.0.0.1.62 (16-April-2026) **GP-ZB
==========================================================
Added segment1 domain in  ceiling tier type 2.

18.0.0.1.63 (16-April-2026) **GP-ZB
==========================================================
Corrected a validation error in tier type2,related to a required field.

18.0.0.1.64 (16-April-2026) **GP-ZB
==========================================================
Corrected the segments all listing in tier2.
added balance field in tier 2.

18.0.0.1.65 (16-April-2026) **GP-ZB TB-260003
==========================================================
Added balance in budget preparation.
Corrected the tab visibility issue in preparation l2.
Added onchange validation for apporved limit fields.
Added label dynaic changes in variance fields.


18.0.0.1.66 (18-April-2026) **MS-ZB TB-260003
==========================================================

Tier 1 and Tier 2 ceiling changes:

18.0.0.1.67 (18-April-2026) **MS-ZB TB-260003
==========================================================

Tier 1 Segments changes

18.0.0.1.68 (18-April-2026) **TB-260003
==========================================================
New model budget.ceiling.type and views
m2m fields added in account groups and budget types.
ceiling_type selection field replaced with budget_ceiling_type_id(m2o) field in all line level models.

18.0.0.1.69 (19-April-2026) **TB-260003
==========================================================
Config menu items renamed.

18.0.0.1.70 (19-April-2026) **TB-260003
==========================================================
Tier2 segment1 domain changes and tier2 load organisations includes all the childs.

18.0.0.1.71 (20-April-2026) **TB-260003
==========================================================
Tier1 ceiling -> page 2 - One2many field visibility changes. 


18.0.0.1.72 (20-April-2026) **MS-ZB
==========================================================
Tier1 ceiling -> page 3 - Load accountds (Removed budget type ceiling type checking)


18.0.0.1.73(20-April-2026) **GP-ZB
==========================================================

Removed visibility condition of tax in central and local details buttons,load org buttons and o2m. 
Renamed all strategic ceiling and ceiling menu,buttons to ceiling/Targets.


18.0.0.1.74 (20-April-2026) **MS-ZB
==========================================================
Budget preparation changes

18.0.0.1.75 (21-April-2026) **SR-ZB
==========================================================
PROPOSED AMOUNT VALIDATION IN TIER 1 AND 2 

18.0.0.1.76 (21-April-2026) **TB-260003
==========================================================
1. Off budget field computation in page 2 in budget preparation.
2. Added new field show in in budget type. 
3. Created 3 new actions based on budget type's show in option.
4. Changed validation based on budget category for fiscal year for budget planning. 


18.0.0.1.77 (21-April-2026) **GP-ZB
==========================================================
*Added reserve and available amount fields in budget ceiling tier1 form.
*Changed the computation of variance fields in budget ceiling tier1.
*Fixed the ceiling tier1 page refresh issue.

18.0.0.1.78 (22-April-2026) **GP-ZB,JA-ZB
==========================================================
1. Fixed the refresh issue in ceiling tier2 and preparation.
2. Corrected the unique constrain of budget preparation.
3. Added dynamic group headers for one2many fields of Tier 1 and strategic ceiling.

18.0.0.1.79 (23-April-2026) **TB-260003
==========================================================
Bug fix - Fixed "not enough values to unpack" error when clicking Fetch Revenue and Fetch Expenditure buttons.

18.0.0.1.80 (23-April-2026) **JA-ZB,SR-ZB
==========================================================
1. Added formula help strings for computed fields in budget planning and strategic ceiling.
2. Changed the color of grouped headers and made it dynamic.

18.0.0.1.81 (23-April-2026) **GP-ZB
==========================================================
1.Added new fy minus1, fy minus2 in revenue and expenditure o2m in strategic ceiling and fetched its value.
2.Added budget category domain in fetch re and fetch exp functions.

18.0.0.1.82 (28-April-2026) **TB-260003 and TB-13430
==========================================================
1. Fixed the issue of revenue and expenditure grouping. (budget_strategic_ceiling.py)
2. Made some of the fields in budget planning based on the budget category and validations are removed if not general budget. (budget_planning.py and xml)
3. Added seperate sequence for general budget, EBF and Tech Expenditure.(budget_planning_sequence.xml)
4. Export/Import templates for teir1 1 and teir 2 ceiling's page-2 and preparations. (budget_ceiling_tier1.py, budget_ceiling_tier1_view.xml),


18.0.0.1.83 (28-April-2026) **GP-ZB,MS-ZB,SR-ZB
==========================================================
1.Corrected the validation based on additional flag in preparation.
2.Oraganzation, account domain fix in preparation.
3.Smart button fix in preparation.
4.Functionality change in fetch historical data in preparation.

18.0.0.1.84 (28-April-2026) **GP-ZB
==========================================================
*Added widget monetary to fields in preparation.
*Added status in list view of budget models.

18.0.0.1.85 (28-April-2026) **GP-ZB
==========================================================
*Corrected the segments listing in preparation l2.
*Renamed history data to historical data.

18.0.0.1.86 (28-April-2026) **GP-ZB
==========================================================
Uncommented the seperate fetch hstorical data functions and commented the old single function.

18.0.0.1.87 (29-April-2026) **JA-ZB
==========================================================
Added translations to character fields in budget models.
Corrected state fields to all budget models list view with color badges.

18.0.0.1.88 (30-April-2026) **JA-ZB
==========================================================
Removed warnings related to this module.


18.0.0.1.89 (04-May-2026) **GP-ZB
==========================================================
Added new Budget Statement models and views.

18.0.0.1.90 (04-May-2026) **SR-ZB,GP-ZB
==========================================================
Removed warnings related to this module.
Added functionality to fetch approved and actual data in budget statements.

18.0.0.1.91 (05-May-2026) **GP-ZB
==========================================================
Added seperate menus for budget statement,categorized as recurrent and capital.

18.0.0.1.92 (05-May-2026) **MB-ZB
==========================================================
Added functinality for fetch preparation in budget statement details.

18.0.0.1.93 (05-May-2026) **GP-ZB
==========================================================
Added functionality for consolidation statements

18.0.0.1.94 (05-May-2026) **GP-ZB
==========================================================
Added functionality for state recurrent and state capital consolidation.
Changed fetch data of expenditure to differentiate capitala nd recurrent.


18.0.0.1.95 (06-May-2026) **TB-260003
==========================================================
1. Added Planning line details tab with segments.  
2. Planning line fields modified for extra budgetary funds. 


18.0.0.1.96 (06-May-2026) **GP-ZB
==========================================================
Added additional details tab and constrains based on total deviations in preparation.

18.0.0.1.97 (08-May-2026) **TB-260003
==========================================================
1. Added a Details breakdown for EBF planning lines with segments and accounts.
2. Added a button to auto-fill previous year amounts and balances based on segment and account configuration.
3. Renamed categories and applied the same setup of EBF to Technical Budget.



18.0.0.1.98 (07-May-2026) **JA-ZB,GP-ZB
==========================================================
1. Moved Additional Details to Budget Preperation
2. Grouped Variance, Off Budget Funding, etc
3. Added approved amount nd requested amount in additional details and added a button to copy the values
4. Corrections related to budget statement fetching values from preparation and planning based on ceiling types.

18.0.0.1.99 (08-May-2026) **JA-ZB,MS-ZB
==========================================================
1. Created list and search views for tier 1 ceiling line details model
2. Created budget circular model and related views and fields
3. Added a button to fetch the data from tier 1 ceiling details to expense and revenue lines of budget circular
4. Added authorization documents for budget circular

18.0.0.2.0 (12-May-2026) **JA-ZB,MS-ZB,GP-ZB
==========================================================
1.Changed the o2m views of circular ,revenue and expenditure and fetched the planned amount.
2.Fetched the general content for consolidation.

18.0.0.2.1 (12-May-2026) **TB-260004, TB-260003
==========================================================
1. Expiry Field in Authorization field was set as required from xml file. Now it required
    condition is managed via common method defined in mixin when applying request validation.
2. Menu item order rearrangement.

18.0.0.2.2 (12-May-2026) **GP-ZB
==========================================================
Corrected the functionality of central and local details value fetching in budget circular.

18.0.0.2.2 (12-May-2026) **SR-ZB
==========================================================
Corrected the functionality of central and local details value fetching in budget circular.
Statusbar duration for
Planning
Strategic Ceiling
Budget Ceiling - Tier 1
Budget Ceiling - Tier 2
Budget Preparation

18.0.0.2.3 (13-May-2026) **GP-ZB
==========================================================
1.Menu correction of budget statement.
2.Revenue and expenditure o2m visibility based on type in budget statement.
3.State recurrent and capital consolidated functionality change.

18.0.0.2.4 (14-May-2026) **GP-ZB
==========================================================
Added current,fy1,fy2 fields in budget ceiling line views.
Changed the account domain in thrid page of ceiling tier1.

18.0.0.2.5 (18-May-2026) **GP-ZB
==========================================================
1.In budget circular splitted the annex1 tab as Annex Revenue and Annex Expenditure.
2.In that added same list view as budget ceiling tier 1 Lines and added o2m searchable widget with default group by filter.

18.0.0.2.6 (19-May-2026) **TB-260003, TB-210050
==========================================================
1. Menu structure changes in budget module. 
2. Added new menu for EBF budget statement. 
3. Added new menu for Generation of State Budget Statement.
4. Added EBF type in option of type field in Ceiling types. 
5. Add new segment1 in for tech budget and ebf and respective domain added in the detail lines.
6. Export and Import templates added for EBF and Tech Budget planning.

18.0.0.2.7 (20-May-2026) **SR-ZB
==========================================================
Dependency of tbip_statusbar_time_widget

18.0.0.2.8 (20-MAY-2026) **TB-210046
==========================================================
Add auth.document.mixin to the model's _inherit list.

18.0.0.2.9 (1-JUNE-2026) **GP-ZB
==========================================================
Budget statements fuctionality change and view change.
Budget preparation and preparation l2 segment constrains.

18.0.0.3.0 (2-JUNE-2026) **JA-ZB
==========================================================
Budget Distribution menu

18.0.0.3.1 (2-JUNE-2026) **GP-ZB
==========================================================
Budget preparation,budget planning page 2 segment and account default get and required conditions.
Corrected the fetch logic of budget statements to fetch only prep lines or planning lines which only have segment1 and account.


18.0.0.3.2 (4-JUNE-2026) **TB-260003
==========================================================
Export and import template in the T2 recurrent Expenditure Ceiling Second Page. 

18.0.0.3.3 (4-JUNE-2026) **TB-260003 and TB-210050
==========================================================
1.Fixed data fetching function in summary lines.
2. Sector priority in perparation l2 model.



18.0.0.3.4 (4-JUNE-2026) **TB-210046 and TB-210050
==========================================================
1.Change the label of the computed name in each budget module depends on the year
2.Remove the One2many searchable widget

18.0.0.3.5 (10-JUNE-2026) **TB-210050
==========================================================
Added new plus+1 and plus+2 allocated and minimum fields in budget preparation sector priority

18.0.0.3.6 (11-JUNE-2026) **TB-210050
==========================================================
sub chapter field label change in budget preparation

18.0.0.3.7 (12-JUNE-2026) **TB-210050
==========================================================
Page label change based on ceiling_type in preparation

18.0.0.3.8 (14-JUNE-2026) **GP-ZB
==========================================================
1.Removed Distribution menu, and budget distribution tab in Bugdet Model.
2.Added show parent account context to account fields in budget lines.

18.0.0.3.9 (15-JUNE-2026) **GP-ZB
==========================================================
Changed the budget availability check as if more than one lines exists in budget lines checked the total balance based on matching segments and accounts.


18.0.0.3.10 (16-JUNE-2026) **GP-ZB
==========================================================
Grouped the dates as Allocation Period in Budget Lines

18.0.0.3.11 (17-JUNE-2026) **TB-210050
==========================================================
Change in page label in planning to support translation.

18.0.0.3.12 (19-JUNE-2026) **TB-210050 and GP-ZB
==========================================================
changes in strategic ceiling fields to support translation and adding string name to additional details page and corrected the button box div issue in statement which was causing revision smart button visibility and change in budget type view xml

18.0.0.3.13 (20-JUNE-2026) **MS-ZB,GP_ZB
==========================================================
Fetch from Procurement Line added in budget preparation l2.
Added translate true attribute to name fields of tier type, macro indicator,budget type models.

18.0.0.3.14 (21-JUNE-2026) **TB-210050
==========================================================
Added translate=true to ceiling type model name field

18.0.0.3.15 (21-JUNE-2026) **TB-210050
==========================================================
change page name from strategic ceiling revenue to strategic revenue targets in strategic ceiling form and adding translate=True to organization sector

18.0.0.3.16 (22-JUNE-2026) **TB-210050
==========================================================
Changed smart button name from gross margin to analysis in analytic accounts

18.0.0.3.17 (22-JUNE-2026) **TB-210050
==========================================================
changed state key from confirm to approved in budget.budget model

18.0.0.3.18 (07-JULY-2026) **GP-ZB
==========================================================
Corrected the page2 tier1,tier2 ceiling detail's segment domain(Quick change done during crp review)

18.0.0.3.19 (07-JULY-2026) **GP-ZB
==========================================================
Corrected the statements consolidated fetching issue.(Quick change done during crp review)
Added new ebf revenue and ebf expenditure ceiling types and chnaged the ebf statements fetching logic based on new ceiling types.
Added ebf reveneue and ebf expenditure two seperate tabs also in generation of state budget statements.

18.0.0.3.20 (08-JULY-2026) **GP-ZB
==========================================================
Corrected the constrain in budget preparation for selecting another fiscal year with same segment,ceiling type combination.There was an issue earlier.

18.0.0.3.21 (08-JULY-2026) **TB-210050
==========================================================
smart button to show the budget plan in strategic ceilings.

18.0.0.3.22 (09-JULY-2026) **GP-ZB
==========================================================
Remove the absolute of income fields (Projected Receipts) in RE to show negative amount. And balance added as abs(income) - abs(expense).

18.0.0.3.23 (09-JULY-2026) **TB-210050
==========================================================
changed confrim key to approved in budget.budget xml

18.0.0.3.24 (21-JULY-2026) **SR-ZB
==========================================================
Commitment to Commitment / Obligations.

18.0.0.3.25 (22-JULY-2026) **GP-ZB
==========================================================
Corrected the fetch procurement lines functionality in preparation page2 to fetch project related lines only in preparation of capital exp and non project lines in recurrent exp.

18.0.0.3.26 (26-JULY-2026) **GP-SR-ZB
==========================================================
1.Changed the logic of segment matching based on lines analytic distribution itself.Changed for balances checking bill,budget lines practical,theatril and commit.

18.0.0.3.27 (28-JULY-2026) **TB-13430
==========================================================
1. Encumbrance amount and Entries button now match each budget line's own segments.

18.0.0.3.28 (30-JULY-2026) **TB-13430
==========================================================
Budget Control validation currency convertion .

18.0.0.3.29 (07-Aug-2026) **JA-ZB
==========================================================
Renamed encumbrance as commitment and commitment as Obligations

18.0.0.3.30 (12-Aug-2026) **JA-ZB
==========================================================
Renamed Is Obligations as Obligations

18.0.0.3.31 (14-Aug-2026) **SB
==========================================================
* Updated Commitment and Obligations fields to readonly

18.0.0.3.32 (18-Sep-2026) **JA-ZB
==========================================================
1. Added a 5 year budget plan smart button resource envelope and removed the same button from strategic ceiling

18.0.0.3.33 (21-Sep-2026) **TB-210050
==========================================================
added allocation budget fields in t1 ceiling lines for fy, fy+1 anf fy+2 views

18.0.0.3.34 (21-Sep-2026) **TB-210050
==========================================================
added missing field in ceiling tier1 line

18.0.0.3.35 (21-Sep-2026) **JA-ZB
==========================================================
1. Added commitment and obligations amounts in budget ceiling ceiling tier 1 details model

18.0.0.3.36 (23-Sep-2026) **TB-210050
==========================================================
Added absolute to project amount in resource envolope to show only positive value and added text-danger class to balance to show in red when the balance is in negative

18.0.0.3.37 (25-Sep-2026) **TB-260003
==========================================================
1. Introduced new models for strategic revenue targets and capital expenditure ceiling. 
2. Strategic ceiling reveneue line model included new action as l2 with new mode lto split the amount based on tax and customs.
3. Data fetch for tax , non tax ,capital exp data is getting fetched from new models introduced rest ceiling types are untouched. 
4. Renamed the existing tier type in analytic account model as expense tier type and introduced new revenue tier type 
    and it is computed by default same as expense tier type. 

18.0.0.3.38 (25-Sep-2026) **JA-ZB
==========================================================
1. Modified the logic in journal entry budget cheque - with segment combinations and account match 
   if not found now system checks the combination with segments and the provided accounts 2 level parents and 
   searches for the budget line

18.0.0.3.39 (25-Sep-2026) **TB-210050
==========================================================
added fetch segments button in preparation to pull segments from t1 ceiling and t2 recurrent ceiling

18.0.0.3.40 (28-Sep-2026) **TB-210050
==========================================================
added coa_level and coa_child_policy in impactpro settings to select the account based on the levels

18.0.0.3.41 (29-Sep-2026) **JA-ZB
==========================================================
1. Added a condition to make L2 button invisible from startegic ceiling revenue lines when ceiling type isn't tax or non-tax
2. Added validation to prevent editing central and local amount fields if ceiling type is capital expenditure in startegic ceiling expenditure lines
3. Corrected the multi level header in strategic ceiling revenue lines
4. Made paid date and currency invisible from budget lines

18.0.0.3.42 (29-Sep-2026) **TB-210050
==========================================================
1. added rec name for preparatin L1.
2. changed the notification for strategic l2 to notify the HODs for organization.
3. added notify ordinator in budget circular.

18.0.0.3.43 (29-Sep-2026) **TB-210050
==========================================================
PDF content restriction based on the ordinator while sending notification and removed required for account field in preparatin l2

18.0.0.3.44 (05-Oct-2026) **TB-210050
==========================================================
removed onchange for account field in preparation.

18.0.3.4.5 (07-OCT-2026) **TB-260003
==========================================================
1. Revenue Targets: restrict to revenue ceiling types, fetch CMR from planned amount and tax/non-tax from L2, error when no lines found, removed Central/Local columns.
2. Renamed capital ceiling to generic strategic.expenditure.ceiling (Capital/Recurrent/CME) with migration; reserve gated to Capital; added Variance fields; removed Central/Local columns.
3. Added Recurrent L2 model; Tier-1 now fetches Capital/Recurrent/CME from the expenditure-ceiling model with Organization field shown.

18.0.3.4.6 (07-OCT-2026) **TB-210050
==========================================================
1. added state and active condition to fetch segments in preparation

18.0.3.4.7 (07-OCT-2026) **TB-260003
==========================================================
1. Change in domain for seg 1 fields in revenue targets and exp ceilings models and enabled reserve feature for recurrent exp also.
2. Added line level validations for exp ceilings model.
3. added booleans for own exp and rev orgs in analytic account model and domain applied for segment1 field in respective models. 
4. added central local field on startegic reveneue targets line model. 

18.0.3.4.8 (08-OCT-2026) **JA-ZB
==========================================================
1. Corrected the multi level heaer of revenue and expenditure lines in startegic ceiling
2. Created a new procurement field and logic to fetch the amount in budget preperation

18.0.3.4.9 (08-OCT-2026) **TB-210050
==========================================================
Added active field in statement.

18.0.3.5.0 (09-OCT-2026) **TB-260003
==========================================================
1. Removed variance fields and _compute_variance from budget.strategic.ceiling.line.expenditure; variance is no longer tracked or computed on the expenditure line.
2. Added l2_variance / l2_variance_plus1 / l2_variance_plus2 (planned amount − sum of L2 line proposed amounts) on the recurrent and revenue L2 models, surfaced on their L2 forms.
3. Added budget type in copy from previous planning functinality.
4. Corrected header grouping in t1 ceilings and strategic ceilings.

18.0.3.5.1 (12-OCT-2026) **TB-260003
==========================================================
1. Added segment1 field in list view of T1 ceilings.
2. compute domain based expense and revenue tier type in t1 ceilings.
3. Changed onchange to write method of compute the strategic expense ceiling lines proposed amt. Planned amount replaced with proposed amount. 
4. Added segment1 fields in list view. 

18.0.3.5.2 (12-OCT-2026) **TB-260003
==========================================================
Removed typo code - IF self. in t1 ceiling py.


18.0.3.5.3 (13-OCT-2026) **TB-210050, TB-210046, TB-260003
==========================================================
1. changed page name in planning view and made group invisible.
2. added readonly true to proposed amount fields in strategic ceiling
3. corrected domain in L2 lines of recurrent and revenue in strategic ceiling
4. added validation in fetch button in strategic ceiling to select organization

18.0.3.5.4 (13-OCT-2026) **TB-210050
==========================================================
Header alignment correction in ceiling tier1

18.0.3.5.5 (13-OCT-2026) **TB-210046
==========================================================
1. Added a Capital-only “Percentage for Distribution” group with a Minimum Local % field for each year.
2. Local must be at least that % of the years Planned or Projected Amount, otherwise a validation error appears.

18.0.3.5.6 (13-OCT-2026) **TB-210050
==========================================================
1. added domain for revenue targets and expenditure ceilings to hide local fields.
2. added domain to ceiling T2 for segment1 field.

18.0.3.5.7 (14-OCT-2026) **TB-260003
==========================================================
1. Changed domain for segment1 field in t1 ceilings. 

18.0.3.5.8 (14-OCT-2026) **TB-260003, TB-210050, TB-210046
==========================================================
1. Export and Import template for DMFAS in resource.
2. In budget circular changed the fetch data function to fetch only approved records and changed the sequence for capital and recurrent and tabs visibility.
3. Bug fix - strategic ceiling l2 fields label computation based on year.  

18.0.3.5.9 (14-OCT-2026) **TB-260003
==========================================================
1.Expenditure ceiling local and central validation

18.0.3.6.0 (14-OCT-2026) **TB-260003, TB-210050, TB-210046
==========================================================
1. Added export and import template features in preparations for salary import and dmfas templates for CMR.
2. Added govt project amts section in Expenditure ceilings form view.
3. Added banner for statements
4. Added Additional details page in statements with data fetch.
5. Added Validations for variance fields in preparations.

18.0.3.6.1 (15-OCT-2026) **TB-210050
==========================================================
Added missing additional details page to statement view

18.0.3.6.2 (16-OCT-2026) **JA-ZB
==========================================================
1. Added validation in budget planning (technical budget) expenditure shouldnt exceed projected receipt
2. Added Commitments and obligations along with procuremnt in budget preperation
3. Added show parent context in ceiling t1 commitment fetching method
4. Added a boolean in analytic accounts to display only those organizations in budget planning
5. Added validation in budget planning, budget preparation, budget ceiling t2 - only able to create records if corresponding budget circular is approved

18.0.3.6.3 (16-OCT-2026) **TB-210046
==========================================================
1.Added Statement authorization document

18.0.3.6.4 (16-OCT-2026) **JA-ZB
==========================================================
1.Fixed the budget preparation and adjustment header misalignment

18.0.3.6.5 (17-OCT-2026) **JA-ZB, TB-210046
==========================================================
1. Removed the validation from exporting empty lines budget perparation L1
2. Added validations for proper organization, account importing
3. Added authorization documents for startegic expenditure ceiling and strategic revenue targets

18.0.3.6.6 (17-OCT-2026) **TB-210050
==========================================================
Removed required=True in account field and also in fetch segment in preparation

18.0.3.6.7 (17-OCT-2026) **JA-ZB
==========================================================
Budget preparation commitment, obligation and procuremnet field visibility in expenditure types only

18.0.3.6.8 (18-OCT-2026) **TB-210050
==========================================================
Budget preparation commitment, obligation and procuremnet field visibility in expenditure types only

18.0.3.6.9 (19-OCT-2026) **TB-210050
==========================================================
Added SOF in resource envolope lines along with export/import

18.0.3.7.0 (19-OCT-2026) **TB-260003
==========================================================
1. Added domain as (own revenue target, renveue tier 1 )and (own expenditure ceilings, expense tier 1 )
 for l2 model revenue and expnditure l2 models.

18.0.3.7.1 (20-OCT-2026) **JA-ZB
==========================================================
1. Commitment fetching logic change in T1 ceilings - fetch child accounts commitments from budget lines

18.0.3.7.2 (22-OCT-2026) **TB-210050
==========================================================
correction in proposed amount calculation in expenditure ceiling lines

18.0.3.7.3 (23-OCT-2026) **TB-210050
==========================================================
correction in load organization in ceiling tier1 line detail

18.0.3.7.4 (25-OCT-2026) **TB-210050
==========================================================
1. correction in load organization in ceiling tier1 line detail for the expenditure type ceiling
2. corrected the label for commitment and obligation field in ceiling detail.

18.0.3.7.5 (26-OCT-2026) **TB-210050
==========================================================
1. domain correction for circular capital

18.0.3.7.6 (26-OCT-2026) **TB-210050, TB-260003
==========================================================
1.corrected get view functions in revenue targets, expenditure ceilings, strategic ceiling L2 models
2. corrected access error in ceiling tier1 and tier2.

18.0.3.7.7 (27-OCT-2026) **TB-210050
==========================================================
1.Added state approved condition for fetching data in recurrent budget from ceilings

18.0.3.7.8 (30-OCT-2026) **TB-210050
==========================================================
removed child only filter for ceiling tier1 segment1 field.

18.0.3.7.9 (02-NOV-2026) **TB-210050
==========================================================
corrected the fetch org in tier2 ceiling to fetch based on the ceiling type.

18.0.3.8.0 (13-NOV-2026) **TB-210050, JA-ZB
==========================================================
1. Added procurement, commitment and obligation in preparation 
2. Budget availability checking - added hierarchy checking for both account and organization

18.0.3.8.1 (13-NOV-2026) **TB-210050
==========================================================
compute label correction for additional detail in preparation.

18.0.3.8.2 (16-NOV-2026) **TB-260003
==========================================================
1. Journal Entry creation on approval of RE, Strategic ceilings, Expenditure ceilings,
     consolidation of preparations and reserve funds and post journal entries on consolidated statements.
2. Added new budget account configurations process for Journal entries related to budget funds configurations.
3. Added preparation references in statements.

18.0.3.8.3 (17-NOV-2026) **TB-210050
==========================================================
changed the variance validation in the preparation and added SOF configuration in impactPRO setting to autofetch the SOF in RE, t1, t2 ceilings, budget preparation.

18.0.3.8.4 (19-NOV-2026) **TB-210050, TB-260003
==========================================================
1. fixed git view function for expenditure ceiling, revenue targets, planning, preparation and statements.
2. Added previous planned and actual fields in tier 1 ceiling along witht he autofetch its value
3. fixed the statement fetch functions.

18.0.3.8.5 (22-NOV-2026) **TB-210050
==========================================================
1. autofetch the value in strategic ceiling when L2 button is clicked.
2. added percentage feature in T1 ceilings to autopopulate proposed amount based on percentage added.

18.0.3.8.6 (20-NOV-2026) **JA-ZB, TB-210050, TB-260003
==========================================================
1. Removed multi level header from strategic ceiling o2m and added computed dynamic labels
2. Added active field in strategic ceiling and updated the fetch logic to fetch active records and previous year planned amounts
3. Removed warnings messages
4. corrected get views to allow segment and its childs
5. corrected the editable restrction in preparation and planning when state is not in draft.

18.0.3.8.7 (25-NOV-2026) **JA-ZB
==========================================================
1. In General state budget statement form view renamed the label from Approved by NA to Submitted to NA.

18.0.3.8.8 (26-NOV-2026) *TB-210046
==========================================================
1.Add a selection field in COA with the options Recurrent, Capital, and Recurrent & Capital, defaulting to Recurrent & Capital, and apply the corresponding account domain in Budget Preparation based on the selected option

18.0.3.8.9 (26-NOV-2026) *TB-210046
==========================================================
1.Updated te prepration domain only for prepration recurrent budget menu

18.0.3.9.0 (26-NOV-2026) *JA-ZB
==========================================================
1. Changed the strings for local, central and variance columns in expenditure ceilings and revenue targets
2. Fixed multilevel headers of revenue targets and expenditure ceilings

18.0.3.9.1 (01-DEC-2026) *TB-210050
==========================================================
1. added invisible condiditin to local and cental fields in T1 ceiling, expenditure ceiling and revenue targets 
2. fixed the segment string labels in budget statement summary

18.0.3.9.2 (03-DEC-2026) **JA-ZB
==========================================================
1. Strategic Ceiling: only one active record allowed per budget year.
2. Revenue Targets / Expenditure Ceiling: added Active field; only one active record allowed per budget year and organization.
3. Revenue L2 / Recurrent L2: lines are no longer auto-populated when the L2 is opened; added "Load Data" button to populate them

18.0.3.9.3 (04-DEC-2026) **TB-210050
==========================================================
1. added planned and actual in the ceiling tier detail account and its computation.

18.0.3.9.4 (07-DEC-2026) **TB-210050
==========================================================
1. added automatic notification for the budget circular when the state is moved to approved.

18.0.3.9.5 (07-DEC-2026) **TB-210050, TB-260003
==========================================================
1. added validation for all the statement menus for blocking the submission for approval if there is no data in respective tabs.
2. changed the central and local field invisible condition in tier1 ceiling, expenditure ceiling and revenue targets.