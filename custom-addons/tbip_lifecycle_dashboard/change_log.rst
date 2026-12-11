18.0.0.0.1(14-Aug-2026) **AM-ZB
==========================================================
New module for Commitment and Obligation Lifecycle

18.0.0.0.2(15-Aug-2026) **AM-ZB
==========================================================
Salary and other Commitment fetching logic added,UI Modified

18.0.0.0.3(15-Aug-2026) **JA-ZB
==========================================================
Cash Basis payment fetch fix

18.0.0.0.4 (16-Aug-2026) **JA-ZB
==========================================================
1. Menu sequence correction

18.0.0.0.5 (16-Aug-2026) **AM-ZB
==========================================================
Fix obligation movements showing multiple bills for a searched bill reference

18.0.0.0.6 (19-Aug-2026) **JA-ZB
==========================================================
Cash basis payment inclusion

18.0.0.0.7 (28-Aug-2026) **AM-ZB
==========================================================
1.Add Segments filter
2.'Tier 1 Only' Filter: Added a new "Only Tier 1" option. You can now filter the dashboard to see only Tier 1
3.Include Fuzzy search in filter.

18.0.0.0.8 (14-Sep-2026) **AM-ZB
==========================================================
1.Add National View filter
2.Align the Organization Summary and Recent Movements section

18.0.0.0.9 (05-Oct-2026) **AM-ZB
===========================================================
1.Global Monetary Scaling: Added support for scaling monetary values (In K, In M, In B) across all dashboard components directly from the global top navigation bar.
2.Segment Security Filtering: Enforced strict user permission checks for all data queries and filter dropdowns. Users will now only see segments they are authorized to access.
3.Nation View Security: The "— All Ministries (Nation) —" view dynamically limits data to only show the specific ministries the user is authorized to view.
4.Default View Mode: The dashboard now defaults to the "Segment Combination" view instead of the "Bill Reference" view upon initial load.
5.Smart Scaling Fallback: If a value is too small to be displayed in the selected scale (for example, trying to view $150K in Billions), the dashboard will automatically display the raw, unscaled number to prevent confusing `$ 0.00` outputs.

18.0.0.0.10 (06-Oct-2026) **AM-ZB
====================================================
1.Monetary Scaling issue M and B Fix 

18.0.0.0.11 (23-Nov-2026) **TB-210046
====================================================
1.Resolved the access error in the Taking Commitment menu.

18.0.0.0.12 (26-Nov-2026) **AM-ZB
==============================================================
1.Added Future-Year Outstanding card, Clear button, and search functionality in summary and movement pop-ups.
2.Updated Segment Combination to display figures only after Search.
3.Removed Export from Scope Summary; retained it in Bill Reference.
4.Improved filter value display and empty-screen guidance.
5.Added Global Monetary Scaling, Segment Security Filtering, and Nation View Security.
6.Updated Default View Mode and Smart Scaling Fallback.

18.0.0.0.13 (26-Nov-2026) **AM-ZB
=================================================================
1.No carry-forward: Balance (Open) is now Commitment Open + Obligation Open of the selected period only. 
2.Budget Balance of the combination: a card after Overall Position with the budget balance of the exact combination in the filters, Allocated − (Practical + Commitment + Obligation). It shows its real sign, red when negative.

18.0.0.0.14 (09-Dec-2026) **AM-ZB
=================================================================
1.Added:Dashboard cards, snapshot, favourites, clickable lifecycle details, and enhanced pop-up filters.
2.Changed:Figure calculations, search behaviour, labels, Organization Summary tree, and UI layout.
3.Removed:Bill Reference view and Export option.
4.Fixed: Filter alignment and duplicate account codes.