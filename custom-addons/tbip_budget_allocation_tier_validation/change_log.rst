18.0.0.1 (14-June-2026) **GP-ZB
==========================================================
New module for Budget Allocation Tier Validation

18.0.0.2 (15-June-2026) **GP-ZB
==========================================================
Corrected Budget Allocation–Distribution mapping. Allocation lines are now recreated after remapping, and approval always creates new budget lines instead of updating existing records.

18.0.0.3 (17-June-2026) **GP-ZB
==========================================================
If the budget is not approved, restarting the budget allocation will unlink the associated budget lines.
If the budget is approved, the system will prevent the restart and display a validation message.

18.0.0.4 (09-July-2026) **TB-210050
==========================================================
changed restart_validation function to call approved key from budget instead of confirm

18.0.0.5 (17-Oct-2026) **210050
==========================================================
Enhanced Reject functionality

18.0.0.6 (17-Oct-2026) **210046
==========================================================
1. Added Authorization Document

18.0.0.7 (26-NOV-2026) **210050
==========================================================
1. removed segment match code
