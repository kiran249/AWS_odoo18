from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectSize(models.Model):
    _name = 'project.size'
    _description = 'Project Size'
    _order = 'min_amount'

    name = fields.Char(string='Name', required=True, translate=True)
    min_amount = fields.Float(
        string='Min Amount (LAK)',
        default=0.0,
        help='Inclusive lower bound. Use 0 for no lower limit.',
    )
    max_amount = fields.Float(
        string='Max Amount (LAK)',
        default=0.0,
        help='Exclusive upper bound. Use 0 for no upper limit (unlimited).',
    )
    active = fields.Boolean(default=True)

    @api.constrains('min_amount', 'max_amount')
    def _check_amounts(self):
        for rec in self:
            if rec.max_amount and rec.min_amount >= rec.max_amount:
                raise ValidationError(
                    _("Max Amount must be greater than Min Amount.")
                )

    @api.depends('name', 'min_amount', 'max_amount')
    def _compute_display_name(self):
        for rec in self:
            if rec.max_amount:
                rec.display_name = f"{rec.name}  (< {rec.max_amount:,.0f} LAK)"
            else:
                rec.display_name = f"{rec.name}  (≥ {rec.min_amount:,.0f} LAK)"
