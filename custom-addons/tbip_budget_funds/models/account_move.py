from odoo import fields, models

class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "tier.validation"]

    budget_adjustment_t1_line_id = fields.Many2one(
        'budget.adjustment.t1.line',
        string="Budget Adjustment Line",
        copy=False,
        readonly=True,
    )


    def action_post(self):
        res = super().action_post()

        print("------------action_post----funds---------------")

        for move in self:
            line = move.budget_adjustment_t1_line_id
            print("----------------line-------------------",line)

            if not line:
                continue

            request_line = line.budget_adjustment_t1_request_line_id
            print("----------------request_line------------------------",request_line)

            if not request_line:
                continue

            if move.journal_id.is_contingency:
                request_line.write({
                    'contingency':
                        request_line.contingency + line.contingency
                })

            elif move.journal_id.is_surrender:
                request_line.write({
                    'undistributed_budget':
                        request_line.undistributed_budget + line.surrendered_budget
                })

        return res
    
    def button_draft(self):
        res = super().button_draft()

        for move in self:
            line = move.budget_adjustment_t1_line_id
            if not line or not line.budget_adjustment_t1_request_line_id:
                continue

            request_line = line.budget_adjustment_t1_request_line_id

            if move.journal_id.is_contingency:
                request_line.contingency -= line.contingency

            elif move.journal_id.is_surrender:
                request_line.undistributed_budget -= line.surrendered_budget

        return res