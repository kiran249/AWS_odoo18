from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import json


class AccountMove(models.Model):
    _inherit = "account.move"






    contingency_id = fields.Many2one('budget.contingency',string='Contingency',copy=False,index=True)
    contingency_bill_fetched = fields.Boolean(string="Contingency Bill Fetched",default=False,copy=False)


    def write(self, vals):
        res = super().write(vals)

        if 'contingency_bill_fetched' not in vals:
            self.filtered(
                lambda m: m.move_type == 'in_invoice'
            ).write({
                'contingency_bill_fetched': False,
            })

        return res

    def action_check_budget_availability(self):
        

        contingency_moves = self.filtered(
            lambda m: m.move_type == 'entry' and  m.contingency_bill_fetched
        )

        if contingency_moves:
            contingency_moves.write({
               
                'matched_budget': True,
                'show_confirm_button': True,
            })
       
        remaining_moves = self - contingency_moves

        if remaining_moves:
            return super(AccountMove, remaining_moves).action_check_budget_availability()

        return True