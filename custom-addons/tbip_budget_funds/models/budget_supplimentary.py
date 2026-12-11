# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class BudgetSupplimentary(models.Model):
    _name = "budget.supplimentary"
    _inherit = ["budget.supplimentary", "tier.validation"]



    def action_approve(self):
        res = super().action_approve()

        account_move_obj = self.env['account.move']

        contingency_account = self.env['account.account'].search([
            ('is_contingency', '=', True)
        ], limit=1)
        if not contingency_account:
            raise ValidationError(_("Contingency account not configured."))

        supplimentary_account = self.env['account.account'].search([
            ('is_supplimentary', '=', True)
        ], limit=1)
        if not supplimentary_account:
            raise ValidationError(_("Supplimentary account not found."))

        mof_analytic = self.env['account.analytic.account'].search([
            ('is_mof', '=', True)
        ], limit=1)

        journal = self.env['account.journal'].search([
            ('is_contingency', '=', True)
        ], limit=1)

        if not journal:
            raise ValidationError(_("Contingency journal not configured."))

        for rec in self:
            amount = sum(
                rec.supplimentary_t1_ids.mapped('additional_budget_granted')
            )

            if amount <= 0:
                continue

            move_vals = {
                'date': fields.Date.context_today(self),
                'ref': rec.name,
                'segment1': mof_analytic.id if mof_analytic else False,
                'journal_id': journal.id,
                'line_ids': [
                    (0, 0, {
                        'name': rec.name,
                        'account_id': contingency_account.id,
                        'debit': amount,
                        'credit': 0.0,
                    }),
                    (0, 0, {
                        'name': rec.name,
                        'account_id': supplimentary_account.id,
                        'debit': 0.0,
                        'credit': amount,
                    }),
                ],
            }

            move = account_move_obj.create(move_vals)
            move.action_post()

        return res

        