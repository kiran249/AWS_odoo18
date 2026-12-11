# -*- encoding: utf-8 -*-

from odoo import api, fields, models, _

class Accountmove(models.Model):
    _inherit = "account.move"
    
    analytic_account_id = fields.Many2one("account.analytic.account", string="Analytic Account")
    
class Accountmoveline(models.Model):
    _inherit = "account.move.line"
    
    analytic_account_id = fields.Many2one("account.analytic.account", string="Analytic Account", related='move_id.analytic_account_id', store=True)
    
    def calculate_settled_till_data(self,date):
        debit_sum=credit_sum=0
        for rec in self:
            if rec.matched_debit_ids:
                for line in rec.matched_debit_ids:
                    if line.max_date <= from_date and line.max_date >= to_date:
                    
                        debit_sum+=line.debit_amount_currency
            if rec.matched_credit_ids:
                for line in rec.matched_credit_ids:
                    if line.max_date <= from_date and line.max_date >= to_date:
                        credit_sum+=line.credit_amount_currency
            
            settle=credit_sum - debit_sum
            return settle    