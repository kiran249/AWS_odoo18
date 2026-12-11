from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

SEGMENT_SELECTION = [
    ("segment%s" % i, "Segment %s" % i) for i in range(1, 11)
] + [("economic", "Economic")]


class SegmentStruct(models.Model):
    _name = "segment.struct"
    _description = "Segment Structure"
    _order = "segment, sequence, id"

    name = fields.Char(string="Name", required=True)
    sequence = fields.Integer(string="Seq", required=True, default=1)
    segment = fields.Selection(SEGMENT_SELECTION, string="Segment", required=True, index=True)
    digits = fields.Integer(string="Digits", required=True, default=2)
    is_organization = fields.Boolean(
        string="Is Organization",
        help="This level is the Organization. Its Code Name is taken from the "
             "top-level analytic account (no parent, same plan) that has the "
             "same code at this level.",
    )

    @api.constrains("is_organization", "segment")
    def _check_one_organization(self):
        for rec in self.filtered("is_organization"):
            if self.search_count([
                ("segment", "=", rec.segment),
                ("is_organization", "=", True),
                ("id", "!=", rec.id),
            ]):
                raise ValidationError(_("Only one level per segment can be the Organization."))



class SegmentLevelStruct(models.Model):
    _name = "segment.level.struct"
    _description = "Analytic Plan Segment Level Structure"
    _order = "plan_id, sequence, id"
 
    plan_id = fields.Many2one(
        "account.analytic.plan", string="Analytic Plan",
        required=True, ondelete="cascade", index=True,
    )
    sequence = fields.Integer(string="Sno", required=True, default=1)
    name = fields.Char(string="Name", required=True)
    digits = fields.Integer(string="Digits", required=True, default=2)
    is_organization = fields.Boolean(
        string="Is Organization",
        help="This level is the Organization (Code Name from the top-level account).",
    )
    segment_struct_id = fields.Many2one(
        "segment.struct", string="Source Level", ondelete="set null", readonly=True,
    )
 
    def _refresh_segment_plans(self, plans):
        """Sync the x_seg_* fields and re-split the accounts of these plans."""
        plans = plans.exists()
        if not plans:
            return
        plans._sync_segment_fields()
        self.env["account.analytic.account"].search(
            [("plan_id", "in", plans.ids)]
        )._split_segment_code()
 
    def write(self, vals):
        res = super().write(vals)
        # rename / re-order / digits changed directly in the plan's lines
        if not self.env.context.get("skip_segment_refresh") and \
                {"name", "sequence", "digits", "is_organization"} & set(vals):
            self._refresh_segment_plans(self.mapped("plan_id"))
        return res
 