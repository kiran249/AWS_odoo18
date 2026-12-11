from odoo import fields, models


class RevisionRequestApproveWizard(models.TransientModel):
    _name = "revision.request.approve.wizard"
    _description = "Approve Revision Request & Create Revision"

    revision_request_ids = fields.Many2many(
        "revision.request",
        string="Revision Requests",
        readonly=True,
    )

    def action_confirm(self):
        """Finalise approval on the wizard's revision request(s), then run the
        actual revision at TOP LEVEL (not nested inside the tier-validation
        write) so the shared revision engine behaves exactly like the manual
        Create Revision wizard: any UserError surfaces to the user instead of
        being silently rolled back, and the returned window action navigates to
        the newly created revision.

        Two phases:
          1. validate_tier() with skip flags -> finalises RR approval. We pass
             defer_auto_revision=True so _validate_tier does NOT itself try to
             create the revision (that must happen here, top-level).
          2. For each RR whose source was Approved at request time and whose
             model has the auto flag, call the engine and return its action.
        """
        self.ensure_one()
        rrs = self.revision_request_ids
        if not rrs:
            return {"type": "ir.actions.act_window_close"}

        rrs.with_context(
            skip_auto_revision_confirm=True,
            defer_auto_revision=True,
        ).validate_tier()

        action = False
        for rr in rrs:
            if (
                rr.source_state_at_request == "approved"
                and rr._auto_revision_enabled()
            ):
                action = rr._run_auto_create_revision()
        return action or {"type": "ir.actions.act_window_close"}
