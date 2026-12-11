from odoo import api, fields, models, _
from odoo.exceptions import UserError



class AccountChapter(models.Model):
    _inherit = "account.chapter"
    _description="Account Chapter"
    # _rec_name="name"
    # _parent_name = "parent_id"
    # _parent_store = True


    # name=fields.Char(string="Name")
    # parent_id=fields.Many2one('account.chapter',string="Parent")
    # child_ids = fields.One2many('account.chapter', 'parent_id', string="Child Chapters")
    # parent_path = fields.Char(index=True)
    # account_ids=fields.Many2many('account.account',string="Accounts")
    # code=fields.Char(string="Code")
    chapter_type = fields.Selection(
        selection=[
            ('income', 'Income'),
            ('expense', 'Expense'),
            ('debt_receipt', 'Debt Receipts'),
            ('debt_payment', 'Debt Payments'),
        ],
        string="Group Type",
        store=True
    )

    budget_ceiling_type_ids = fields.Many2many(
        'budget.ceiling.type',
        string="Budget Ceiling Types",
    )

    ceiling_type = fields.Selection(
        selection=[
            ('tax', 'Tax'),
            ('non_tax', 'Non-Tax'),
            ('centrally_managed', 'Centrally Managed Revenues'),
            ('recurrent_expenditure', 'Recurrent Expenditure'),
            ('capital_expenditure', 'Capital Expenditure'),
            ('centrally_managed_expenses', 'Centrally Managed Expenses'),
        ],
        string="Ceiling Type",
        store=True
    )

    # formula = fields.Char(
    #     string="Balance Formula",
    #     help="Use field names like income, expense, debt. Example: income - expense - debt"
    # )

    # @api.onchange('parent_id')
    # def _onchange_parent_id(self):
    #     for rec in self:
    #         if rec.parent_id and (rec.chapter_type or rec.formula):
    #             rec.update({
    #                 'chapter_type': False,
    #                 'formula': False,
    #             })
    #             return {
    #                 'warning': {
    #                     'title': "Warning",
    #                     'message': "Chapter Type and Formula were cleared because a parent is selected.",
    #                 }
    #             }


    # def name_get(self):
    #     return [(record.id, record.display_name or record.name) for record in self]
    #
    # @api.model
    # def name_search(self, name='', args=None, operator='ilike', limit=100):
    #     args = args or []
    #     domain = []
    #     if name:
    #         domain = ['|', ('name', operator, name), ('code', operator, name)]
    #     recs = self.search(domain + args, limit=limit)
    #     return recs.name_get()
    #
    #
    # @api.depends('name', 'code')
    # def _compute_display_name(self):
    #     for record in self:
    #         if record.code:
    #             record.display_name = f"{record.name} - [{record.code}]"
    #         else:
    #             record.display_name = record.name

    # @api.depends('name', 'code', 'parent_id.display_name')
    # def _compute_display_name(self):
    #     for record in self:
    #         # build hierarchical path
    #         parts = []
    #         current = record
    #         while current:
    #             label = f"{record.name} - {record.code}" if current.code else current.name
    #             parts.insert(0, label)
    #             current = current.parent_id
    #         record.display_name = " / ".join(parts)

