18.0.0.1 (07-December-2026) **SR-ZB
==========================================================
1. Introduced tier validation for Hard Lock To Date (account.hard.lock).

18.0.0.2 (07-DEC-2026) **AK-ZB
==========================================================
1. Hard Lock approval (Hard Lock: Set to Approved) must be the final approval step; a warning is shown while other approvals are still pending.
2. Hard Lock final approval opens the Upload Financial Audit Statement wizard (tbip_account_lock_date); existing documents are loaded and can be removed or added; approval continues on Confirm.
3. Approval History page added to the existing Hard Lock form notebook (tbip_account_lock_date) instead of a separate notebook.
4. Hard Lock warning sticky notification removed (now an alert inside the wizard).
