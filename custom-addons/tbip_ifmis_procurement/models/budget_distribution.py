from odoo import api, fields, models, _
import json
from odoo.exceptions import ValidationError


class BudgetDistribution(models.Model):
    _inherit = "budget.distribution"
    _description = "Budget Line"

   
    procurement_plan_l1_id = fields.Many2one('procurement.plan.line', string="Procurement Plan L1")
    procurement_plan_l2_id = fields.Many2one('procurement.plan.product.detail', string="Procurement Plan L2")
    procurement_plan_l3_id = fields.Many2one('procurement.plan.segment.detail', string="Procurement Plan L3")
   