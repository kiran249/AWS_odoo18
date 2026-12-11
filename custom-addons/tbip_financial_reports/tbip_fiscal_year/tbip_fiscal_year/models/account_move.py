from odoo import api, fields, models, _
from odoo.exceptions import UserError




class AccountMove(models.Model):
    _inherit = "account.move"
    
      
    @api.model
    def _check_period_open(self, date):
        skip = self.env.user.has_group('tbip_fiscal_year.group_allow_post_closed_periods')
        if skip:
            return
        period = self.env['account.fiscal.period'].search([
            ('date_from', '<=', date),
            ('date_to', '>=', date),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        print("==============================period",period)
        if not period:
            raise UserError(_("There is no valid Fiscal Period available for the selected date."))
        if period and period.state != 'open':
            raise UserError("Posting or modifying this entry is not allowed as its Accounting Period is Closed")

    def button_cancel(self):
        for move in self:
            move._check_period_open(move.date)
        return super().button_cancel()

    def button_draft(self):
        for move in self:
            move._check_period_open(move.date)
        return super().button_draft()
    
    
    def action_post(self):
        for move in self:
            move._check_period_open(move.date)   
        return super().action_post()
    
    
    