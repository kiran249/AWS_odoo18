from odoo import api, fields, models, _
from odoo.exceptions import UserError


class BudgetAllocationMassUpdateWizard(models.TransientModel):
    _name = 'budget.allocation.mass.update.wizard'
    _description = 'Budget Allocation Mass Update'

    parameters_id = fields.Many2one(
        'budget.allocation.parameters',
        string='Parameters',
        required=True,
    )
    # Which field to update, and whether to update it.
    update_budget_type = fields.Boolean(string='Update Allocation Type')
    account_budget_type = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_budget_type'].selection,
        string='Allocation Type',
    )
    update_allocation_method = fields.Boolean(string='Update Allocation Method')
    account_allocation_method = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_allocation_method'].selection,
        string='Allocation Method',
    )
    update_allocation_percentage = fields.Boolean(string='Update Allocation Percentage')
    allocation_percentage = fields.Float(string='Allocation Percentage', digits=(16, 2))
    update_periodicity = fields.Boolean(string='Update Periodicity')
    account_periodicity = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_periodicity'].selection,
        string='Periodicity',
    )
    update_status = fields.Boolean(string='Update Budget Allocation Status')
    account_budget_allocation_status = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_budget_allocation_status'].selection,
        string='Budget Allocation Status',
    )

    def action_apply(self):
        """Apply the ticked field(s) to every line in a single write()."""
        self.ensure_one()
        vals = {}
        if self.update_budget_type:
            vals['account_budget_type'] = self.account_budget_type
        if self.update_allocation_method:
            vals['account_allocation_method'] = self.account_allocation_method
        if self.update_allocation_percentage:
            vals['allocation_percentage'] = self.allocation_percentage
        if self.update_periodicity:
            vals['account_periodicity'] = self.account_periodicity
        if self.update_status:
            vals['account_budget_allocation_status'] = self.account_budget_allocation_status

        if not vals:
            raise UserError(_('Select at least one field to update.'))

        lines = self.parameters_id.line_ids
        if not lines:
            raise UserError(_('There are no lines to update.'))
        # One bulk write across all lines.
        lines.write(vals)
        return {'type': 'ir.actions.act_window_close'}
