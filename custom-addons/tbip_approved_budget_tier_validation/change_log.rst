18.0.0.1 (03-June-2026) **TB-210050
==========================================================
* Initial release: tier validation support for ``approved.budget`` model.
* Adds multi-level approval workflow with history tracking.
* Reuses ``history.move`` with new ``approved_budget_id`` FK.
* Authorization Documents tab and Approval History tab injected into form view.
* Batch Validate / Reject Tier buttons on list view.
* Server actions for approve/reset-to-draft wired to tier.definition seed data.

18.0.0.2 (09-June-2026) **TB-260003
==========================================================
Removed the tbip_approved_budget dependency from tbip_approved_budget_tier_validation and added it to tbip_budget_distribution. 

18.0.0.3 (17-OCT-2026) **TB-210046
==========================================================
Added auth validation in request function

18.0.0.4 (26-NOV-2026) **TB-210050
==========================================================
1. removed segment check and exception code