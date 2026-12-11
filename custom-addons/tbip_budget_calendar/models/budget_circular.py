from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class BudgetCircular(models.Model):
    _inherit = 'budget.circular'

    calendar_line_ids = fields.One2many(
        'budget.calendar.line',
        'circular_id',
        string='Budget Calendar Activities',
        readonly=True,
    )

    def action_fetch_calendar_lines(self):
        for rec in self:
            if not rec.budget_year_id:
                raise ValidationError(
                    _("Please select a Budget Year before fetching calendar lines.")
                )

            # Unlink previous fetch
            rec.calendar_line_ids.write({'circular_id': False})

            calendar_lines = self.env['budget.calendar.line'].search([
                ('calendar_id.fiscal_year_id', '=', rec.budget_year_id.id),
                ('show_in_circular', '=', True),
            ])

            if not calendar_lines:
                raise ValidationError(
                    _("No Calendar Activities marked 'Show in Circular' found for fiscal year: %s")
                    % rec.budget_year_id.display_name
                )

            calendar_lines.write({'circular_id': rec.id})