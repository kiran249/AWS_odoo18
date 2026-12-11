from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FiscalReasonWizard(models.TransientModel):
    _name = 'fiscal.reason.wizard'
    _description = 'Reason for Reopening / Rejecting'

    action = fields.Selection([
        ('reopen_year', 'Reopen Fiscal Year'),
        ('reopen_period', 'Reopen Period'),
        ('reject', 'Reject Request'),
    ], required=True, readonly=True)
    res_model = fields.Char(required=True, readonly=True)
    res_ids = fields.Json(required=True, readonly=True)
    reason = fields.Text(required=True)
    delete_closing_entry = fields.Boolean(
        help='Delete the closing entry instead of reversing it. Only possible when the closing '
             'journal is not secured (no hash). Otherwise it is reversed.')
    record_names = fields.Char(compute='_compute_record_names')

    @api.depends('res_model', 'res_ids')
    def _compute_record_names(self):
        for wiz in self:
            if wiz.res_model and wiz.res_ids:
                wiz.record_names = ', '.join(self.env[wiz.res_model].browse(wiz.res_ids).mapped('display_name'))
            else:
                wiz.record_names = False

    def action_confirm(self):
        self.ensure_one()
        if not (self.reason or '').strip():
            raise UserError(_('A reason is required.'))
        records = self.env[self.res_model].browse(self.res_ids)
        if self.action == 'reopen_year':
            records._action_reopen_year(self.reason, self.delete_closing_entry)
        elif self.action == 'reopen_period':
            records.with_context(fiscal_reopen_reason=self.reason).action_open_period()
        elif self.action == 'reject':
            records._reject_request(self.reason)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
