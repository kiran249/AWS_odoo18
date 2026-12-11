from odoo import models, fields, _


class BudgetInstructionsLineReasonWizard(models.TransientModel):
    _name = 'budget.instructions.line.reason.wizard'
    _description = 'Budget Instructions Line Remarks Wizard'

    line_id = fields.Many2one('budget.instructions.line', required=True, ondelete='cascade')
    reason_html = fields.Html(string='Remarks', sanitize=False)  # sanitize=False is critical
    readonly_mode = fields.Boolean(default=True)