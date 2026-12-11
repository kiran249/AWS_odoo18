from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class BudgetRowItem(models.Model):
    _name = 'budget.row.item'
    _description = 'Budget Row Item'
    _order = 'sequence, id'
    _rec_name = 'display_name'

    name = fields.Char(string='Name', required=True,translate=True)
    code = fields.Char(string='Code', help='Row label e.g. I, 1, a, A')
    sequence = fields.Integer(string='Sequence', default=10)
    parent_id = fields.Many2one(
        comodel_name='budget.row.item',
        string='Parent Row',
        ondelete='cascade',
        index=True,
    )
    child_ids = fields.One2many(
        comodel_name='budget.row.item',
        inverse_name='parent_id',
        string='Child Rows',
    )
    level = fields.Integer(
        string='Level',
        compute='_compute_level',
        store=True,
        recursive=True,
    )
    is_computed = fields.Boolean(
        string='Auto Sum',
        default=False,
        help='If checked, this row value is auto-computed '
             'from its children. Users cannot edit it.',
    )
    formula = fields.Char(
        string='Formula',
        help='Formula using row codes and operators +, -, *, /, '
             'parentheses. Example: (A+B)*C or A+B-C. '
             'Leave empty for manual entry or Auto Sum.',
    )
    row_color = fields.Char(
        string='Row Color',
        help='Background color for the entire row.',
    )
    text_style = fields.Selection(
        selection=[
            ('normal', 'Normal'),
            ('bold', 'Bold'),
            ('italic', 'Italic'),
            ('underline', 'Underline'),
            ('strikethrough', 'Strikethrough'),
            ('bold_italic', 'Bold + Italic'),
        ],
        string='Text Style',
        default='normal',
    )
    budget_plan_type_id = fields.Many2one(
        comodel_name='budget.plan.type',
        string='Budget Type',
        required=True,
        ondelete='cascade',
        index=True,
    )
    active = fields.Boolean(default=True)
    display_name = fields.Char(
        compute='_compute_display_name',
        store=True,
        translate=True,
    )

    @api.depends('parent_id', 'parent_id.level')
    def _compute_level(self):
        for rec in self:
            if rec.parent_id:
                rec.level = rec.parent_id.level + 1
            else:
                rec.level = 0

    @api.depends('code', 'name')
    @api.depends_context('lang')
    def _compute_display_name(self):
        for rec in self:
            if rec.code:
                rec.display_name = f'{rec.code}. {rec.name}'
            else:
                rec.display_name = rec.name

    @api.constrains('parent_id')
    def _check_parent_recursion(self):
        if not self._check_recursion():
            raise ValidationError(
                _('You cannot create recursive row items.')
            )

    @api.constrains('is_computed', 'formula')
    def _check_formula_with_computed(self):
        for rec in self:
            if rec.is_computed and rec.formula:
                raise ValidationError(
                    _('You cannot add formula when Auto Sum is enabled. '
                      'Please disable it and then define the formula.')
                )
