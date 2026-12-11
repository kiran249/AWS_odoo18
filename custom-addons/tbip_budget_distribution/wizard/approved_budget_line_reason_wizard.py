from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ApprovedBudgetLineReasonWizard(models.TransientModel):
    _name = 'approved.budget.line.reason.wizard'
    _description = 'Approved Budget Line Remarks Wizard'

    line_id = fields.Many2one('approved.budget.line', required=True, ondelete='cascade')
    reason_html = fields.Html(string='Remarks')
    readonly_mode = fields.Boolean()

    def action_save(self):
        self.ensure_one()
        if self.line_id.approved_budget_id.state != 'draft':
            raise UserError(_("Remarks can only be edited in Draft state."))
        self.line_id.reason_html = self.reason_html
        return {'type': 'ir.actions.act_window_close'}