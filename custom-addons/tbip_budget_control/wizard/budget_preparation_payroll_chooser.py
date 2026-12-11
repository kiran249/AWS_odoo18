from odoo import api, fields, models, _
from odoo.exceptions import UserError


class BudgetPreparationPayrollChooser(models.TransientModel):
    _name = 'budget.preparation.payroll.chooser'
    _description = 'Payroll Data — Export or Import chooser'

    l1_id = fields.Many2one('budget.preparation.l1', required=True)
    year_type = fields.Selection([
        ('current', 'Current FY'),
        ('plus_1', 'FY + 1'),
        ('plus_2', 'FY + 2'),
    ], required=True)

    def action_export(self):
        """Export the Payroll template for the chosen year."""
        self.ensure_one()
        return self.l1_id.with_context(
            year_type=self.year_type
        ).action_export_payroll_l2_template()

    def action_import(self):
        """Open the Payroll import wizard for the chosen year."""
        self.ensure_one()
        return self.l1_id.with_context(
            year_type=self.year_type
        ).action_open_payroll_import_l2_wizard()
