from odoo import fields, models,api, _
from odoo.exceptions import ValidationError

BUDGET_ALLOC_FIELDS = [
    'account_budget_type',
    'account_allocation_method',
    'account_periodicity',
]

class AccountAccount(models.Model):
    _inherit = 'account.account'

    account_budget_type = fields.Selection(
        selection=[
            ('global', 'Global'),
            ('centrally_managed', 'Centrally Managed'),
            ('bu_managed', 'Budget Unit Managed'),
        ],
        string='Allocation Type',
    )
    account_allocation_method = fields.Selection(
        selection=[
            ('uniform', 'Uniform'),
            ('percentage', 'Percentage'),
            ('manual', 'Manual'),
        ],
        string='Allocation Method',
    )
    account_periodicity = fields.Selection(
        selection=[
            ('annually', 'Annually'),
            ('semi_annually', 'Semi-Annually'),
            ('quarterly', 'Quarterly'),
            ('monthly', 'Monthly'),
        ],
        string='Periodicity',
    )
    account_budget_allocation_status = fields.Selection(
        selection=[
            ('active', 'Activated'),
            ('archive', 'Not Activated'),
        ],
        string='Budget Allocation Status',default="active"
    )
    
    allocation_percentage = fields.Float(
        string='Allocation Percentage',
        digits=(16, 2),
        help='Percentage of the budget allocated to this account.',
    )


    @api.constrains(
        'account_budget_type',
        'account_allocation_method',
        'allocation_percentage',
        'account_periodicity',
    )
    def _check_budget_allocation_fields(self):
        for rec in self:
            values = {f: rec[f] for f in BUDGET_ALLOC_FIELDS}
            if rec.account_allocation_method == 'percentage':
                values['allocation_percentage'] = rec.allocation_percentage

            filled = [
                f for f, v in values.items()
                if (f == 'allocation_percentage' and v and v > 0)
                or (f != 'allocation_percentage' and v not in (False, None, '', 0, 0.0))
            ]
            empty = [f for f in values if f not in filled]

            if filled and empty:
                labels = [rec._fields[f].string for f in empty]
                raise ValidationError(_(
                    "Please fill all budget allocation fields before saving.\n"
                    "Missing: %s"
                ) % ", ".join(labels))

            if rec.account_allocation_method == 'percentage' and rec.allocation_percentage <= 0:
                raise ValidationError(_(
                    "Allocation Percentage must be greater than 0."
                ))