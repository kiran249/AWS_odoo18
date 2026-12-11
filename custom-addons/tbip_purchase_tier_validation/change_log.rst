18.0.1.0.0(16-JUNE-2026) **TB-210046
==========================================================
Add Change log

18.0.1.0.1 (16-JULY-2026) **TB-260004
==========================================================
1. Added some helper methods to support the action to be happened when cancellation occurs to orders.

18.0.1.0.2 (18-JULY-2026) **SB
==========================================================
1. Updated manifest depends :- added 'tbip_purchase_extension'

18.0.1.0.3 (21-JULY-2026) **SB
==========================================================
1. Removed partner_id domain for PO 

18.0.1.0.4 (23-JULY-2026) **SB
==========================================================
1. Changed RFQ to Draft in PO state label 

18.0.1.0.5 (23-JULY-2026) **SB
==========================================================
1. Added Document validation methods in PO approval request

18.0.1.0.6 (23-OCT-2026) **SB
==========================================================
1. Updated PurchaseOrder to add new state
2. Updated validate_tier(), request_validation(), restart_validation() in class  
for handling Cancellation/Termination

18.0.1.0.7 (23-OCT-2026) **SB
==========================================================
1. Updated request_validation() to call _check_is_milestone_achievement()

18.0.1.0.8 (09-NOV-2026) **SB
==========================================================
1. Updated classs TierValidation and PurchaseOrder to handle Cancellation/Termination reject

18.0.1.0.9 (14-NOV-2026) **TB-13430
==========================================================
1. Tier definition for contracts and purchase orders: if only the Organization is set, it applies to all contracts of that Organization."
