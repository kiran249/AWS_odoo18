from odoo import models, _


class RevisionConfig(models.Model):
    _inherit = "revision.config"

    def create_revision(self, record, comment=None):
        """Wrap the revision engine so that creating a revision from a source
        record consumes the approved Revision Request that authorised it.

        This enforces the one-shot rule: one approved revision request yields
        exactly one revision. The request to consume is resolved BEFORE the
        engine archives the source (archiving flips the active flag and could
        otherwise disturb the lookup), then marked consumed only after the
        engine call succeeds so a failed/blocked revision leaves the request
        reusable.

        Two entry points:
        * Manual button / wizard -> no RR in context, so we search for the
          approved-and-unconsumed request on the source record.
        * Automatic on approval -> the triggering RR is passed via
          ``consume_revision_request_id`` in the context, because at that point
          the RR's custom ``state`` is still 'pending_approval' (the
          "Set to Approve" post-approve action runs later), so a state-based
          search would miss it.
        """
        self.ensure_one()
        record.ensure_one()

        approved_rr = False
        forced_rr_id = self.env.context.get("consume_revision_request_id")
        if forced_rr_id:
            approved_rr = self.env["revision.request"].sudo().browse(
                forced_rr_id
            ).exists()
        elif "revision_allowed" in record._fields:
            # Only source models wired to revision requests carry this field.
            approved_rr = self.env["revision.request"].sudo().search(
                [
                    ("source_model", "=", record._name),
                    ("source_res_id", "=", record.id),
                    ("state", "=", "approved"),
                    ("consumed", "=", False),
                ],
                order="id desc",
                limit=1,
            )

        result = super().create_revision(record, comment=comment)

        if approved_rr and not approved_rr.consumed:
            approved_rr.write({"consumed": True})
            if hasattr(approved_rr, "message_post"):
                approved_rr.message_post(
                    body=_(
                        "Consumed: a revision was created on the source record."
                    )
                )

        return result
