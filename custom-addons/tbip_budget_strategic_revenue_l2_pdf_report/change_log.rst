18.0.0.1 (12-June-2026) **TB-210046
==========================================================
Added pdf report for budget Statement. 


18.0.0.2 (28-Sep-2026) **TB-260003
==========================================================
1.The PDF template is selected dynamically through a model.

18.0.0.3 (28-Sep-2026) **TB-260003
==========================================================
Inherited the mixin (added _name + pdf.template.mixin to _inherit) and 
replaced the inlined template-selection block with content = rec._get_pdf_print_body().

18.0.0.4 (29-Sept-2026) **JA-ZB
==========================================================
modified the notify ordinators method to send an email with pdf report attached

18.0.0.5 (29-Sept-2026) **TB-210050
==========================================================
modified the notify ordinators method to send an email to HODs instead of ordinator with pdf report attached

18.0.0.6 (09-OCT-2026) **TB-210046
==========================================================
1.Monetary amounts in the PDF (Tier 1 and Financing data rows, group rows and Total rows) follow the selected monetary display format (Default / K / M / B)

18.0.0.7 (12-OCT-2026) **TB-210050
==========================================================
1.Added Record Rule

18.0.0.8 (13-OCT-2026) **TB-210050
==========================================================
modified notification to attache PDF in the notification

18.0.0.9 (15-OCT-2026) **TB-210046
==========================================================
1.Domain Fix

18.0.1.0 (20-OCT-2026) **TB-210046
==========================================================
1.Fixed blank PDF sent through the notify button.

18.0.1.1 (24-Nov-2026) **TB-210046
==========================================================
1.Address translation issue in Budget PDF reports in all Budget PDF Reports.
2.Remove monetary format for each cell or field instead show a generic label to view in Default, K, M, B outside the label. 