from odoo import models


class Base(models.AbstractModel):
    """Refresh sibling revision counts when a record from a revision-
    managed model is deleted. Without this, x_revision_count goes stale
    after manual deletes - create_revision and restore both call
    _refresh_counts on the family, but unlink previously had no hook."""

    _inherit = "base"

    def unlink(self):
        # Cheap O(1) gate: if the marker field isn't on this model, this
        # model isn't revision-managed at all - skip the lookup entirely.
        if "x_unrevisioned_name" not in self._fields:
            return super().unlink()

        config = self.env["revision.config"].sudo().search(
            [("model_name", "=", self._name), ("enabled", "=", True)],
            limit=1,
        )
        if not config:
            return super().unlink()

        # Snapshot base names of every record about to be deleted, so we
        # can refresh the surviving siblings after the deletion lands.
        nf = config.name_field
        base_names = set()
        for rec in self.with_context(active_test=False):
            base = rec["x_unrevisioned_name"]
            if not base and nf in rec._fields:
                base = rec[nf]
            if base:
                base_names.add(base)

        result = super().unlink()

        for base_name in base_names:
            config._refresh_counts(base_name)

        return result