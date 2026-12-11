18.0.0.0.1 (29-OCT-2026) **TB-210054
==========================================================
* Converted the module into TBIP format. O2M tables in forms (such as order lines) now have a toolbar to search lines, edit many lines at once, export or import lines with Excel, copy lines, and show parent and child lines as a tree.

18.0.0.0.2 (30-OCT-2026) **TB-210054
==========================================================
* Toolbar is shown only to users in the "Enhanced Tables / User" group
* Added a button to delete the selected lines in one step
* Excel export now includes only the selected lines when lines are selected

18.0.0.0.3 (04-NOV-2026) **TB-210054
==========================================================
* Editing tools (import, paste, bulk edit, duplicate, delete) are available only while the record is in an allowed state, set in the system parameter "tbip_web_o2m_enhanced.edit_states" (default: draft)
* Line selection and export remain available in every state, including on read-only lines, so selected lines can always be exported
* Column filters now also apply to lines grouped with the O2M search bar: group counts and totals show only the filtered lines

18.0.0.0.4 (05-NOV-2026) **TB-210054
==========================================================
* Faster bulk delete, edit, duplicate and import (All lines applied at once)
* Instant "Select all" on large tables
* Bulk edit uses Odoo's standard dropdown with "Search More..." for many2one and many2many values