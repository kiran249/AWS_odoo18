from odoo import api, fields, models, _

import json

from lxml import etree

FUND_TYPE_SELECTION = [
    ('surrender', 'Undistributed'),
    ('contingency', 'Contingency'),
    ('emergency', 'Emergency'),
    ('reserve', 'Reserve'),
    ('general_budget_fund', 'General Budget Fund'),
    ('govt_priority', 'Govt Priority Projects'),
    ('recurrent_prepared', 'Recurrent Prepared'),
    ('capital_prepared', 'Capital Prepared'),
    ('capital_reserve', 'Capital Reserve'),
    ('additional_from_reserve', 'Additional Fund from Reserve (Recurrent)'),
    ('additional_from_capital_reserve', 'Additional Fund from Reserve (Capital)'),
    ('additional_from_govt', 'Additional Fund from Govt'),
]


class BudgetAccountConfig(models.Model):
    _name = 'budget.account.config'
    _description = 'Budget Account Configuration'

    name = fields.Char(string='Name', required=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Budget Year', required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    line_ids = fields.One2many('budget.account.config.line', 'config_id', string='Configurations')
    active = fields.Boolean(string="Active", default=True)

    _sql_constraints = [
        ('unique_fiscal_year_company',
         'unique(fiscal_year_id, company_id)',
         'A Budget Account Configuration already exists for this budget year.'),
    ]

    @api.model
    def _get_config_line(self, fiscal_year, fund_type, company=None):
        """Return the config line for a budget year + fund type (empty if none)."""
        if not fiscal_year or not fund_type:
            return self.env['budget.account.config.line']
        company = company or self.env.company
        config = self.search([
            ('fiscal_year_id', '=', fiscal_year.id),
            ('company_id', '=', company.id),
        ], limit=1)
        return config.line_ids.filtered(lambda l: l.fund_type == fund_type)[:1]
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta or not view_meta.get('arch'):
                continue
            arch_str = view_meta['arch']
            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue
            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )
                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue
                node.set("string", plan.name or field_name.capitalize())
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user,
                    allowed_field,
                    self.env['account.analytic.account']
                )
                # allowed_ids = allowed_values.ids
                # node.set(
                #     "domain",
                #     f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]"
                # ) 

                allowed_ids = allowed_values.ids
                restrict = f"('id','child_of',{allowed_ids})," if allowed_ids else ""
                node.set(
                    "domain",
                    f"[{restrict}('plan_id','=',{plan.id}),('block_entries','=',False)]"
                )
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

class BudgetAccountConfigLine(models.Model):
    _name = 'budget.account.config.line'
    _description = 'Budget Account Configuration Line'

    config_id = fields.Many2one('budget.account.config', required=True, ondelete='cascade')
    fund_type = fields.Selection(FUND_TYPE_SELECTION, string='Fund Type', required=True)
    post_entry = fields.Boolean(string='Post Journal Entry', default=True)
    journal_id = fields.Many2one('account.journal', string='Journal')
    debit_account_id = fields.Many2one('account.account', string='Debit Account', context={'show_parent_account': True})
    credit_account_id = fields.Many2one('account.account', string='Credit Account', context={'show_parent_account': True})
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    company_id = fields.Many2one(related='config_id.company_id', store=True)
    currency_id = fields.Many2one(related='config_id.currency_id', readonly=True)

    _sql_constraints = [
        ('unique_fund_type_per_config',
         'unique(config_id, fund_type)',
         'This fund type is already configured in this document.'),
    ]