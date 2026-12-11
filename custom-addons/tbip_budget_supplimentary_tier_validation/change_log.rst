18.0.0.1 (25-June-25) **TB-210046
==========================================================
* Initial release: tier validation support for ``budget.supplimentary`` model.
* Adds multi-level approval workflow with history tracking.
* Reuses ``history.move`` with new ``budget_supplimentary_id`` FK.
* Approval History tab injected into form view.
* Batch Validate / Reject Tier buttons on list view.
* Server actions for approve/reset-to-draft wired to tier.definition seed data.


18.0.0.2 (26-June-25) **GP-ZB
==========================================================
Called a function _create_budget_adjustment_t1() in approve action.

18.0.0.3 (08-Oct-26) **TB-210050
==========================================================
added rejected banner and its permanent reject function

18.0.0.4 (16-Oct-2026) **210046
==========================================================
1. Added Authorization Document

18.0.0.5 (17-Oct-2026) **210050
==========================================================
1. Added reject key in state field.

18.0.0.6 (27-Nov-2026) **JA-ZB
==========================================================
1. Tier validation segemnt mandatory correction