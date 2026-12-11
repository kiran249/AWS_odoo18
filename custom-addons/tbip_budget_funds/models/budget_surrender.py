from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class BudgetSurrender(models.Model):
    _name = "budget.surrender"
    _inherit = ["budget.surrender", "tier.validation"]

    def action_approve(self):
        res = super().action_approve()

        move_obj = self.env['account.move']

        surrender_journal = self.env['account.journal'].search([
            ('is_surrender', '=', True)
        ], limit=1)
        if not surrender_journal:
            raise ValidationError(_("Please configure a Surrender Journal."))

        surrender_account = self.env['account.account'].search([
            ('is_surrender', '=', True)
        ], limit=1)
        if not surrender_account:
            raise ValidationError(_("Please configure a Surrender Account."))

        opening_balance_account = self.env['account.account'].search([
            ('opening_balance_adjustment', '=', True)
        ], limit=1)
        if not opening_balance_account:
            raise ValidationError(_("Opening Balance Adjustment account not found."))

        mof_analytic = self.env['account.analytic.account'].search([
            ('is_mof', '=', True)
        ], limit=1)

        for rec in self:
            
            amount = sum(
                rec.surrender_line_ids.mapped('acceptable_surrender_amount')
            )

            if amount <= 0:
                continue

            move = move_obj.create({
                'journal_id': surrender_journal.id,
                'date': fields.Date.context_today(self),
                'ref': rec.name,
                'segment1': mof_analytic.id if mof_analytic else False,
                'line_ids': [
                    (0, 0, {
                        'name': rec.name,
                        'account_id': surrender_account.id,
                        'debit': amount,
                        'credit': 0.0,
                    }),
                    (0, 0, {
                        'name': rec.name,
                        'account_id': opening_balance_account.id,
                        'debit': 0.0,
                        'credit': amount,
                    }),
                ]
            })

            move.action_post()

        return res