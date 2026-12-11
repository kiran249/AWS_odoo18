from odoo import fields, models, api, _
from odoo.exceptions import ValidationError


class BudgetType(models.Model):
    _name = 'budget.plan.type'
    _description = 'Budget Plan Type'
    _order = 'name'

    name = fields.Char(string='Name', required=True,translate=True)
    code = fields.Char(string='Code', required=True)
    active = fields.Boolean(string='Active', default=True)
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('active', 'Active'),
        ],
        string='Status',
        default='draft'
        
    )
    sequence_id = fields.Many2one(
        comodel_name='ir.sequence',
        string='Plan Sequence',
        default=lambda self: self.env.ref(
            'tbip_budget_plan.seq_5yr_budget_plan', raise_if_not_found=False
        ),
        help='Sequence used to generate Budget Plan names '
             'for this budget type.',
    )
    row_item_ids = fields.One2many(
        comodel_name='budget.row.item',
        inverse_name='budget_plan_type_id',
        string='Row Items',
    )
    column_ids = fields.One2many(
        comodel_name='budget.column',
        inverse_name='budget_plan_type_id',
        string='Columns',
    )

    _sql_constraints = [
        ('name_uniq', 'unique(name)', 'Budget Type name must be unique!'),
        ('code_uniq', 'unique(code)', 'Budget Type code must be unique!'),
    ]

    def action_set_active(self):
        for rec in self:
            if not rec.row_item_ids or not rec.column_ids:
                raise ValidationError(
                    _('Cannot activate "%s": please configure '
                      'at least one row item and one column.',
                      rec.name)
                )
            if not rec.sequence_id:
                raise ValidationError(
                    _('Cannot activate "%s": please assign a '
                      'Plan Sequence.', rec.name)
                )
            rec.state = 'active'

    def action_set_draft(self):
        for rec in self:
            rec.state = 'draft'
