from odoo import fields, models, _
from odoo.exceptions import UserError

AUDIT_ACTIONS = [
    ('open', 'Year Opened'),
    ('set_draft', 'Set to Draft'),
    ('open_period', 'Period Opened'),
    ('soft_close', 'Period Soft-closed'),
    ('close_period', 'Period Closed'),
    ('reopen_period', 'Period Reopened'),
    ('close_year', 'Year Closed'),
    ('reopen_year', 'Year Reopened'),
    ('request', 'Approval Requested'),
    ('approve', 'Request Approved'),
    ('reject', 'Request Rejected'),
    ('instruction_sent', 'Closing Instruction Sent'),
]


class AccountFiscalAuditLog(models.Model):
    _name = 'account.fiscal.audit.log'
    _description = 'Fiscal Closing Audit Log'
    _order = 'date desc, id desc'
    _rec_name = 'action'

    date = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True)
    user_id = fields.Many2one('res.users', string='User', required=True, readonly=True,
        default=lambda self: self.env.user)
    action = fields.Selection(AUDIT_ACTIONS, required=True, readonly=True)
    fiscalyear_id = fields.Many2one('account.fiscal.year', string='Fiscal Year', ondelete='set null',
        readonly=True, index=True)
    period_id = fields.Many2one('account.fiscal.period', string='Period', ondelete='set null',
        readonly=True, index=True)
    company_id = fields.Many2one('res.company', readonly=True, default=lambda self: self.env.company)
    reason = fields.Text(readonly=True)
    details = fields.Text(readonly=True)

    def write(self, vals):
        raise UserError(_('Audit log entries cannot be modified.'))

    def unlink(self):
        raise UserError(_('Audit log entries cannot be deleted.'))