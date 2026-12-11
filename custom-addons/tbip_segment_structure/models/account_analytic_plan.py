import hashlib
import re
from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError
SEGMENT_FIELD_PREFIX = "x_seg_"


def segment_field_name(name):
    key = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_")
    if not key: 
        key = hashlib.md5((name or "").encode()).hexdigest()[:10]
    return (SEGMENT_FIELD_PREFIX + key)[:60]


class AccountAnalyticPlan(models.Model):
    _inherit = "account.analytic.plan"

    segment_level_struct_ids = fields.One2many(
        "segment.level.struct", "plan_id", string="Segment Level Structure", copy=True,
    )
    segment_total_digits = fields.Integer(
        string="Total Digits", compute="_compute_segment_total_digits", store=True,
    )

    @api.depends("segment_level_struct_ids.digits")
    def _compute_segment_total_digits(self):
        for plan in self:
            plan.segment_total_digits = sum(plan.segment_level_struct_ids.mapped("digits"))

    @api.model
    def _segment_field_names_in_use(self):
        """Field names for all level names currently used by any plan."""
        names = self.env["segment.level.struct"].sudo().search([]).mapped("name")
        return {segment_field_name(n): n for n in names if n}

    def _sync_segment_fields(self):
        """Make the x_seg_* fields match the level names in use:
        create missing ones, delete ones no plan uses anymore."""
        model = self.env["ir.model"].sudo()._get("account.analytic.account")
        Fields = self.env["ir.model.fields"].sudo()
        existing = Fields.search([
            ("model_id", "=", model.id),
            ("name", "=like", SEGMENT_FIELD_PREFIX + "%"),
            ("state", "=", "manual"),
        ])
        in_use = self._segment_field_names_in_use()

        # delete fields of renamed / removed levels
        obsolete = existing.filtered(lambda f: f.name not in in_use)
        if obsolete:
            obsolete.unlink()

        # create fields for new level names; keep labels up to date
        existing_names = {f.name: f for f in existing - obsolete}
        for fname, label in in_use.items():
            field = existing_names.get(fname)
            if field:
                if field.field_description != label:
                    field.field_description = label
                continue
            Fields.create({
                "name": fname,
                "field_description": label,
                "model_id": model.id,
                "ttype": "char",
                "store": True,
                "index": True,
                "copied": False,
                "readonly": True,
                "state": "manual",
            })
        # refresh cached views so Group By shows the current names
        self.env.registry.clear_cache("templates")

    def action_load_segment_struct(self):
        """Replace the plan's level lines with the master structure of its segment."""
        for plan in self:
            if not plan.segments:
                raise UserError(_("Please select a Segment on plan '%s' first.", plan.name))
            structs = self.env["segment.struct"].search(
                [("segment", "=", plan.segments)], order="sequence, id"
            )
            if not structs:
                raise UserError(_("No Segment Structure is defined for this segment."))
            plan.segment_level_struct_ids.unlink()
            plan.write({
                "segment_level_struct_ids": [
                    Command.create({
                        "sequence": s.sequence,
                        "name": s.name,
                        "digits": s.digits,
                        "is_organization": s.is_organization,
                        "segment_struct_id": s.id,
                    })
                    for s in structs
                ]
            })
        self._sync_segment_fields()
        # Re-split the codes of the analytic accounts of these plans
        self.env["account.analytic.account"].search(
            [("plan_id", "in", self.ids)]
        )._split_segment_code()
        return True