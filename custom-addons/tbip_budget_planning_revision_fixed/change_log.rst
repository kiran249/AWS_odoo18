18.0.0.1 (30-MAR-2026) TB-SH
==========================================================
Created a new module, This module extends the Budget Planning module to support revision workflows.
It allows users to archive an approved budget planning and create a new revision copy with all data including the budget matrix preserved.
- archieve button aperence change and revision record reset to draft ,
- wizard for comment and archieve history in approval history
 
18.0.0.2 (6-APR-2026) **TB-260003
==========================================================
Changed revision module features, moved active boolean to budget plan module, 
restore button added for archived records.

18.0.0.3 (6-APR-2026) **TB-260003
==========================================================
Added comment field for restore button wizard. 

18.0.0.4 (21-APR-2026) **TB-260003
==========================================================
Update revision record with the latest updates in budget.planning model.

18.0.0.5 (20-May-2026) **TB-260003
==========================================================
Fixed revision creation failure for Resource Envelope category caused by
cascade copy of auth.document.record dropping res_model. Skip copying
document_record_ids on Resource Envelope revisions so the mixin can
auto-populate fresh document slots on the new revision.