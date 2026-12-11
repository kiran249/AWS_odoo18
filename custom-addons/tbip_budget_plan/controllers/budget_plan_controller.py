from odoo import http
from odoo.http import request


class BudgetPlanController(http.Controller):

    @http.route(
        '/budget_plan/get_matrix_data',
        type='json',
        auth='user',
    )
    def get_matrix_data(self, plan_id):
        plan = request.env['budget.plan'].browse(int(plan_id))
        if not plan.exists():
            return {'error': 'Plan not found'}
        return plan.get_matrix_data()

    @http.route(
        '/budget_plan/save_cell',
        type='json',
        auth='user',
    )
    def save_cell(self, line_id, amount):
        line = request.env['budget.plan.line'].browse(int(line_id))
        if not line.exists():
            return {'error': 'Line not found'}
        if line.is_computed:
            return {'error': 'Cannot edit computed rows'}
        line.write({'amount': float(amount)})
        # Recompute totals and return updated data
        plan = line.plan_id
        plan._recompute_totals()
        return plan.get_matrix_data()

    @http.route(
        '/budget_plan/save_all_cells',
        type='json',
        auth='user',
    )
    def save_all_cells(self, plan_id, cell_values):
        """Batch save: cell_values = [{line_id, amount}, ...]"""
        plan = request.env['budget.plan'].browse(int(plan_id))
        if not plan.exists():
            return {'error': 'Plan not found'}
        for cell in cell_values:
            line = request.env['budget.plan.line'].browse(
                int(cell['line_id'])
            )
            if line.exists() and not line.is_computed:
                line.write({'amount': float(cell['amount'])})
        plan._recompute_totals()
        return plan.get_matrix_data()
