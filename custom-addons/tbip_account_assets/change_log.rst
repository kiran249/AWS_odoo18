18.0.0.1 (10-Aug-2026) **TB-210046
==========================================================
1. Converted into ImpactPRO format from  ERP Heritage

18.0.0.2 (10-Aug-2026) **TB-260003
=====================================================
Introduced the asset acquisition process request and asset registry enhancements of the asset.asset model
and customised as per the process of asset acquisition process 

18.0.0.3 (08-Sep-2026) **TB-260003
=====================================================
Acquisition journal entry gated by source: in models/asset.py, 
_post_acquisition_entry() now posts the acquisition capitalisation entry only when the asset's source is manual or state_system; 
assets from other sources (procurement, project, etc.) 
activate normally but skip the entry, avoiding a duplicate posting and the associated budget-line check.

18.0.0.4 (11-Sep-2026) **TB-210050
=====================================================
1.Added Required conditions to asset category when is asset is true in product form

18.0.0.5 (11-Sep-2026) **TB-210050
=====================================================
1. Changed the asset icon

18.0.0.6 (11-09-2026) **TB-210050
==========================================================
removed groups linked to assets

18.0.0.7 (15-09-2026) **TB-260003
==========================================================
Fixed the "Oops!" crash on opening an asset, hid the Accounting section, made segment1 mandatory and serial unique per company, 
allowed expense-type accounts in the category Asset Account, 
and added the cascading geo domains (with a geo_plan_id field) so registry location fields filter correctly.

18.0.0.8 (15-09-2026) **JA-ZB
==========================================================
Moved erp related settings from account base module settings to asset monetization settings

18.0.0.9 (15-09-2026) **260003
==========================================================
Location dropdowns now filter to the geo plan and show nothing when unresolved, instead of listing all analytic accounts.

18.0.0.10 (16-09-2026) **TB-210050
==========================================================
removed ERP heritage report from settings

18.0.0.11 (06-11-2026) **JA-ZB
==========================================================
1. Fields autopoulate from parent category in asset category
2. Method field label change based on asset classification

18.0.0.12 (18-11-2026) **TB-210050
==========================================================
1. Removed the warnings and reports.

18.0.0.13 (27-11-2026) **JA-ZB
==========================================================
1. Added parent menu for reports

18.0.0.14 (04-12-2026) **TB-210046
==========================================================
1. Hided the location group

18.0.0.15 (09-12-2026) **TB-210046
==========================================================
1. The hidden fields depend on the selected depreciation method (Manual).