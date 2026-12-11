18.0.0.1 (20-Aug-2026) **AM-ZB
==========================================================
Created the module for cash flow forecast consolidation dashboard 

18.0.0.2(02-Nov-2026) – **AM-ZB
==========================================================
1. Removed Fiscal Year Opening Cash Balance; opening balance is fetched from configured bank/cash journals and allocated by Organisation using Segment 1.
2. Added filters: Fiscal Year, Plan Type, Time Period, Quarter, Month, Parent Organisation, Organisation and Public Debt.
3. Added summary cards: Total Revenue, Total Expenditure, Net Cash Position, Opening TSA Balance and Expected Closing Balance, with previous-year comparison.
4. Added organisation-wise Revenue and Expenditure tables with Annual, Quarterly and Monthly views, totals and CSV export.
5. Enabled hierarchical drill-down across ministries, provinces and tiered organisations, including HQ-level plans and breadcrumbs.
6. Added a Monthly Cash Plan table showing Revenue, Expenditure and Net Cash Flow with organisation-level drill-down.
7. Amounts follow the systray currency display settings and currency decimals.
8. Expenditure is counted only when included in an approved Tier I Consolidated Cash Plan.
9. Monthly figures use approved Monthly Consolidated Cash Plans; otherwise, they fall back to the approved Annual Consolidated Cash Plan.
10. Public debt inflows are classified under Revenue and debt servicing under Expenditure.