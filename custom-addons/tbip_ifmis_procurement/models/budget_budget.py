from odoo import models, fields, api

class BudgetBudget(models.Model):
    _inherit = "budget.budget"

    def action_approve(self):
        print("--------------------------action_approve--------------------------")
        res = super().action_approve()

        for rec in self:
            for prep in rec.budget_distribution_ids:
                print("--------------------------prep-",prep,prep.procurement_plan_l1_id)
                if prep.procurement_plan_l1_id:
                    prep.procurement_plan_l1_id.sudo().write({
                        'approved_budget_amount': prep.approved_amount,
                    })                    
                    # prep.procurement_plan_l1_id.sudo()._generate_procurement_plan_item_id()                    
                    prep.procurement_plan_l1_id.plan_id.sudo().write({
                        'budget_approved': True
                    })

        return res