18.0.0.0 (25-March-2026) **TB-260003
==========================================================
Created this module for extending the Budget Plan Module and presenting a PDF Report for it

18.0.0.1 (26-March-2026) **TB-260003
==========================================================
Modified the report for rendering dynamic placeholders from HTML fields in report

18.0.0.2 (1-April-2026) **JA-ZB
==========================================================
Corrected the aligment of header logo and company info

18.0.0.3 (28-April-2026) **JA-ZB
==========================================================
bug fix - Computed childs were not being counted to totals

18.0.0.4 (28-July-2026) **TB-210046
==========================================================
1.Currency formatting in budget plan pdf report

18.0.0.5 (22-Sep-2026) **TB-210046
==========================================================
1.Added expand/collapse state support to the Budget Matrix PDF.
2.The PDF now captures the exact collapsed rows from the live Budget Matrix widget.
3.Python recursively hides the children of collapsed rows during PDF generation.
4.The implementation now uses the same live component state as the UI.
5.This ensures the PDF accurately matches the expand/collapse state displayed on screen.

18.0.0.6 (28-Sep-2026) **TB-210046
==========================================================
1.The PDF template is selected dynamically through a model.

18.0.0.7 (29-Sep-2026) **TB-260003
==========================================================
1. Monetary formatting of the pdf report content based on the Monetary scaling.
2. Added master pdf template mixin model as inherit.

18.0.0.8 (24-Nov-2026) **TB-210046
==========================================================
1.Address translation issue in Budget PDF reports in all Budget PDF Reports.
2.Remove monetary format for each cell or field instead show a generic label to view in Default, K, M, B outside the label. 