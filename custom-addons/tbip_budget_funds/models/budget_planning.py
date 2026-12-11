
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class BudgetPlanning(models.Model):
    _name = "budget.planning"
    _inherit = ["budget.planning", "tier.validation"]
    
    
    journal_entry_id = fields.Many2one("account.move",string="Journal Item",copy=False,)

    def action_approve(self):
        res = super().action_approve()

        account_move_obj = self.env['account.move']

        contingency_account = self.env['account.account'].search([
            ('is_contingency', '=', True)
        ], limit=1)
        if not contingency_account:
            raise ValidationError(_("Contingency account not configured."))

        opening_balance_account = self.env['account.account'].search([
            ('opening_balance_adjustment', '=', True)
        ], limit=1)
        if not opening_balance_account:
            raise ValidationError(_("Opening Balance Adjustment account not found."))

        mof_analytic = self.env['account.analytic.account'].search([
            ('is_mof', '=', True)
        ], limit=1)

        journal = self.env['account.journal'].search([
            ('is_contingency', '=', True)
        ], limit=1)
        if not journal:
            raise ValidationError(_("Contingency journal not configured."))

        for rec in self:
            

            if rec.contingency_amount <= 0:
                continue
            
            today = fields.Date.to_date(fields.Date.context_today(self))
            move_date = today.replace(year=rec.fiscal_year_id.date_from.year)

            move = account_move_obj.create({
                'date': move_date,
                'ref': rec.name,
                'segment1': mof_analytic.id if mof_analytic else False,
                'journal_id': journal.id,
                'line_ids': [
                    (0, 0, {
                        'name': rec.name,
                        'account_id': contingency_account.id,
                        'debit': rec.contingency_amount,
                        'credit': 0.0,
                    }),
                    (0, 0, {
                        'name': rec.name,
                        'account_id': opening_balance_account.id,
                        'debit': 0.0,
                        'credit': rec.contingency_amount,
                    }),
                ],
            })

            move.action_post()
            rec.journal_entry_id = move.id


        return res
    
    
   