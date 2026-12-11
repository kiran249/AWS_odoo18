18.0.0.1.12 (11-May-2026) **TB-260004
==========================================================
1. Replaced the Vvalidation methods for document authorization of partner model

18.0.0.0.13 (20-JULY-2026) **TB-13430
==========================================================

1. A Reason is now required on the form when a supplier's Sub Status is set to Inactive, Suspended or Blacklisted;
   the reason is recorded in the chatter. (No blocking server-side constraint, so approval is unaffected.)

18.0.0.0.14 (20-JULY-2026) **TB-13430
==========================================================

1. Added a hidden is_new flag (True until first approval). A never-approved vendor keeps Sub Status "New" 
   on reject/return/restart; once approved (is_new set False) a restart/return uses "Edit" instead. Approval still moves it to "Active".
2. Deactivation reason field name to Reason

18.0.0.0.15 (24-SEPTEMBER-2026) **SB
==========================================================

1. Updated 'Vendors'-menu action

18.0.0.0.16 (23-October-2026) **SB
==========================================================
1. Updated request_validation() in tier_validation to check atleast one bank account

18.0.0.0.17 (05-November-2026) **SB
==========================================================
1. Updated request_validation() and restart_validation() in class TierValidation  for handling major field changes

18.0.0.0.18 (15-November-2026) **SB
==========================================================
1. Added new methods _archive_vendor_documents() and _unarchive_vendor_documents() in ResPartner
2. Updated restart_validation in TierValidation 