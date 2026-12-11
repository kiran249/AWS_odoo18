from odoo import api, fields, models, _
from odoo.exceptions import ValidationError,UserError




class BudgetAdjustmentT1(models.Model):
    _inherit = 'budget.adjustment.t1'
    
    
    show_supplimentary = fields.Boolean(compute="_compute_show_supplimentary",store=False)


    @api.depends("to_line_ids.budget_supplimentary_id")  
    def _compute_show_supplimentary(self):
        for rec in self:
            rec.show_supplimentary = any(
                rec.to_line_ids.mapped("budget_supplimentary_id")
            )
    
    
    
    
class BudgetAdjustmentT1Line(models.Model):
    _inherit = 'budget.adjustment.t1.line'
    
    
    budget_supplimentary_id = fields.Many2one('budget.supplimentary',string="Supplimentary")
