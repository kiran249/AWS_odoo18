18.0.0.1 (26-June-2026) **TB-210046
==========================================================
Added Pdf report for budget supplimentary

18.0.0.2 (28-Sep-2026) **TB-210046
==========================================================
1.The PDF template is selected dynamically through a model.

18.0.0.3 (06-OCT-2026) **TB-210046
==========================================================
1.Added Print? selection on Tier 1 and Financing lines (none ticked or all ticked prints all lines, partial prints the ticked lines; not applied while Group By is active).
2.The PDF follows the live search domain, group-by and fold/unfold state of each line tab, captured separately per tab; the last state of a tab is kept when switching tabs.
3.Grouped and nested groups are rendered with bold headings and aggregated totals, in the same order as the UI; collapsed groups print only their heading row.
4.Group labels for Account / Group / Sub Group are read through the existing SQL helpers, so grouping by parent accounts no longer raises an access error.
5.PDF table layout aligned with the Budget Statement PDF: fixed column widths, bordered grid, repeated header row, Total row on the printed lines; no trailing blank page after the last table.

18.0.0.4 (09-OCT-2026) **TB-210046
==========================================================
1.Monetary amounts in the PDF (Tier 1 and Financing data rows, group rows and Total rows) follow the selected monetary display format (Default / K / M / B)

18.0.0.5 (12-OCT-2026) **JA-ZB
==========================================================
1. Corrected multi level for supplimentary budget header display

18.0.0.6 (12-OCT-2026) **JA-ZB
==========================================================
1. Domain Fix
 
18.0.0.7 (24-Nov-2026) **TB-210046
==========================================================
1.Address translation issue in Budget PDF reports in all Budget PDF Reports.
2.Remove monetary format for each cell or field instead show a generic label to view in Default, K, M, B outside the label. 
 
