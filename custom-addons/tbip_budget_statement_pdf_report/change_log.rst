18.0.0.1 (12-June-2026) **TB-210046
==========================================================
Added pdf report for budget Statement. 

18.0.0.2 (25-Sep-2026) **TB-210046
==========================================================
1.Added expand/collapse state support to the Budget Matrix PDF.
2.The PDF now captures the exact collapsed rows from the live Budget Matrix widget.
3.Python recursively hides the children of collapsed rows during PDF generation.
4.The implementation now uses the same live component state as the UI.
5.This ensures the PDF accurately matches the expand/collapse state displayed on screen.

18.0.0.3 (28-Sep-2026) **TB-210046
==========================================================
1.The PDF template is selected dynamically through a model.

18.0.0.4 (05-OCT-2026) **TB-210046
==========================================================
1.Inherited pdf.template.mixin in the report to fetch the updated template.

18.0.0.5 (08-OCT-2026) **JA-ZB
==========================================================
1.Corrected the multi level header alignment

18.0.0.6 (09-OCT-2026) **TB-210046
==========================================================
1.Monetary amounts in the PDF (Tier 1 and Financing data rows, group rows and Total rows) follow the selected monetary display format (Default / K / M / B)

18.0.0.7 (14-OCT-2026) **TB-210046
==========================================================
1. Domain filter fix 


18.0.0.8 (15-OCT-2026) **TB-210046
==========================================================
1. Enhanced the Budget Statement PDF Report by  additional content  information from the Budget Preparation Report.

18.0.0.9 (24-Nov-2026) **TB-210046
==========================================================
1.Address translation issue in Budget PDF reports in all Budget PDF Reports.
2.Remove monetary format for each cell or field instead show a generic label to view in Default, K, M, B outside the label. 