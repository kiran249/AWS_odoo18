18.0.0.1 (17-JAN-2026) **TB-260003
==========================================================
Module converted into tbip format

18.0.0.2 (14-Apr-2026) **TB-260003
==========================================================
Overrode _compute_current_balance so that view-type accounts display the aggregated balance of 
all their descendant leaf accounts instead of showing 0. Non-view accounts remain unchanged.

18.0.0.3 (12-May-2026) **TB-260003
==========================================================
FIX - Propagate show_parent_account context in action_open_journal_items to prevent access 
error on Balance smart button for view accounts.

18.0.0.4 (12-May-2026) **ZB-MS
==========================================================
FIX - Exclude system defined accounts from the report when the corresponding checkbox is unticked.  

18.0.0.5 (29-July-2026) **TB-210053
==========================================================
Renamed all chart of account hierarchy into economic segment 

18.0.0.6 (21-Sep-2026) **TB-210050
==========================================================
Renamed the report_type selection field key from COA based to Economic Segment based and also the get_heading function name to Economic Segment

18.0.0.7 (21-Sep-2026) **TB-210050
==========================================================
Renamed the chart of account to economic segment in the excel report header.

18.0.0.8 (28-Sep-2026) **TB-260003
==========================================================
Introduced COA level computations

18.0.0.9 (28-Sep-2026) **TB-260003
==========================================================
bug fix - removed store=True, recursive=True for coa level which is not required.

18.0.0.10 (29-Sep-2026) **JA-ZB
==========================================================
Renamed the economic segment xlsx report 

18.0.1.1 (7-OCT-2026) **TB-260003
==========================================================
Fix - COA Level starts from 0 instead of 1