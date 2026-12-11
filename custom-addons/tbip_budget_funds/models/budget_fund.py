import json

from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


class BudgetFund(models.Model):
    _name = 'budget.fund'
    _description = 'Budget Funds'

    name = fields.Char(
        default='Budget Fund',
        required=True,
        translate=True
    )

    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        required=True
    )

    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company
    )

    line_ids = fields.One2many(
        'budget.fund.line',
        'fund_id',
        string='Funds'
    )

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



class BudgetFundLine(models.Model):
    _name = 'budget.fund.line'
    _description = 'Budget Fund Line'
    _order = 'sequence,id'

    sequence = fields.Integer(
        string='Sr No'
    )

    fund_id = fields.Many2one(
        'budget.fund',
        required=True,
        ondelete='cascade'
    )

    fund_type = fields.Selection([
        ('surrender', 'Undistributed'),
        ('contingency', 'Contingency'),
        ('emergency','Emergency'),
        ('reserve', 'Reserve Fund'),
        ('capital_reserve', 'Capital Reserve Fund'),
        ('general_budget_fund', 'General Budget Fund'),
        ('govt_priority', 'Govt Priority Project Fund'),
        ('prepared', 'Prepared Amount Fund'),
    ], required=True)

    segment2 = fields.Many2one(
        'account.analytic.account',
        string="Segment2",
    )

    account_id = fields.Many2one(
        'account.account',
        context={'show_parent_account': True},
        required=True
    )

    debit_amount = fields.Monetary(
        string='In',
        currency_field='currency_id',
        compute='_compute_amounts',
        store=False,
    )

    credit_amount = fields.Monetary(
        string='Out',
        currency_field='currency_id',
        compute='_compute_amounts',
        store=False,
    )

    balance = fields.Monetary(
        currency_field='currency_id',
        compute='_compute_amounts',
        store=False,
    )

    currency_id = fields.Many2one(
        'res.currency',
        related='fund_id.company_id.currency_id'
    )

    company_id = fields.Many2one(
        'res.company',
        related='fund_id.company_id'
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('sequence') and vals.get('variable_id'):
                last_line = self.search(
                    [('fund_id', '=', vals['fund_id'])],
                    order='sequence desc',
                    limit=1
                )
                vals['sequence'] = (last_line.sequence or 0) + 1
        return super().create(vals_list)

    @api.constrains('fund_id', 'fund_type')
    def _check_unique_variable_type(self):
        for rec in self:
            duplicate = self.search([
                ('id', '!=', rec.id),
                ('fund_id', '=', rec.fund_id.id),
                ('fund_type', '=', rec.fund_type),
            ], limit=1)

            if duplicate:
                raise ValidationError(_(
                    "Only one line is allowed for variable type '%s'."
                ) % dict(self._fields['fund_type'].selection).get(rec.variable_type))
            
    @api.onchange('fund_type')
    def _onchange_fund_type(self):

        self.account_id = False

        if self.fund_type == 'contingency':
            account = self.env['account.account'].search([
                ('is_contingency', '=', True)
            ], limit=1)

            self.account_id = account

        elif self.fund_type == 'surrender':
            account = self.env['account.account'].search([
                ('is_surrender', '=', True)
            ], limit=1)

            self.account_id = account
        
        elif self.fund_type == 'emergency':
            account = self.env['account.account'].search([
                ('is_emergency', '=', True)
            ], limit=1)
            self.account_id = account

        elif self.fund_type == 'general_budget_fund':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'general_budget_fund', self.fund_id.company_id)
            self.account_id = line.debit_account_id

        elif self.fund_type == 'reserve':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'reserve', self.fund_id.company_id)
            self.account_id = line.debit_account_id

        elif self.fund_type == 'govt_priority':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'govt_priority', self.fund_id.company_id)
            self.account_id = line.debit_account_id

        elif self.fund_type == 'capital_reserve':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'capital_reserve', self.fund_id.company_id)
            self.account_id = line.debit_account_id

        elif self.fund_type == 'prepared':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'recurrent_prepared', self.fund_id.company_id)
            self.account_id = line.debit_account_id

    @api.depends('fund_type')
    def _compute_amounts(self):
        for rec in self:
            domain = []

            if rec.fund_type == 'contingency':
                account = self.env['account.account'].search([
                    ('is_contingency', '=', True)
                ], limit=1)

                if account:
                    domain.append(('general_account_id', '=', account.id))

            elif rec.fund_type == 'surrender':
                account = self.env['account.account'].search([
                    ('is_surrender', '=', True)
                ], limit=1)
            
            elif rec.fund_type == 'emergency':
                account = self.env['account.account'].search([
                    ('is_emergency', '=', True)
                ], limit=1)

                if account:
                    domain.append(('general_account_id', '=', account.id))

            elif rec.fund_type == 'general_budget_fund':
                line = self.env['budget.account.config']._get_config_line(
                    rec.fund_id.fiscal_year_id, 'general_budget_fund', rec.fund_id.company_id)
                if line.debit_account_id:
                    domain.append(('general_account_id', '=', line.debit_account_id.id))
            elif rec.fund_type == 'reserve':
                line = self.env['budget.account.config']._get_config_line(
                    rec.fund_id.fiscal_year_id, 'reserve', rec.fund_id.company_id)
                if line.debit_account_id:
                    domain.append(('general_account_id', '=', line.debit_account_id.id))
            elif rec.fund_type == 'govt_priority':
                line = self.env['budget.account.config']._get_config_line(
                    rec.fund_id.fiscal_year_id, 'govt_priority', rec.fund_id.company_id)
                if line.debit_account_id:
                    domain.append(('general_account_id', '=', line.debit_account_id.id))
            elif rec.fund_type == 'capital_reserve':
                line = self.env['budget.account.config']._get_config_line(
                    rec.fund_id.fiscal_year_id, 'capital_reserve', rec.fund_id.company_id)
                if line.debit_account_id:
                    domain.append(('general_account_id', '=', line.debit_account_id.id))

            elif rec.fund_type == 'prepared':
                line = self.env['budget.account.config']._get_config_line(
                    rec.fund_id.fiscal_year_id, 'recurrent_prepared', rec.fund_id.company_id)
                if line.debit_account_id:
                    domain.append(('general_account_id', '=', line.debit_account_id.id))

            lines = self.env['account.analytic.line'].search(domain)
            positive = abs(sum(
                lines.filtered(lambda l: l.amount < 0).mapped('amount')
            ))

            negative = abs(sum(
                lines.filtered(lambda l: l.amount > 0).mapped('amount')
            ))

            rec.debit_amount = positive
            rec.credit_amount = negative
            rec.balance = positive - negative

    
    

    def _get_variable_domain(self):
        self.ensure_one()

        if self.fund_type == 'contingency':
            return [('general_account_id.is_contingency', '=', True)]
        elif self.fund_type == 'surrender':
            return [('general_account_id.is_surrender', '=', True)]
        elif self.fund_type == 'emergency':
            return [('general_account_id.is_emergency', '=', True)]
        elif self.fund_type == 'general_budget_fund':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'general_budget_fund', self.fund_id.company_id)
            if line.debit_account_id:
                return [('general_account_id', '=', line.debit_account_id.id)]
            return []
        elif self.fund_type == 'reserve':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'reserve', self.fund_id.company_id)
            if line.debit_account_id:
                return [('general_account_id', '=', line.debit_account_id.id)]
            return []     
           
        elif self.fund_type == 'govt_priority':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'govt_priority', self.fund_id.company_id)
            if line.debit_account_id:
                return [('general_account_id', '=', line.debit_account_id.id)]
            return []       
        elif self.fund_type == 'capital_reserve':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'capital_reserve', self.fund_id.company_id)
            if line.debit_account_id:
                return [('general_account_id', '=', line.debit_account_id.id)]
            return [] 
        elif self.fund_type == 'prepared':
            line = self.env['budget.account.config']._get_config_line(
                self.fund_id.fiscal_year_id, 'recurrent_prepared', self.fund_id.company_id)
            if line.debit_account_id:
                return [('general_account_id', '=', line.debit_account_id.id)]
            return []

        return []

    def action_view_debit_items(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Debit Items',
            'res_model': 'account.analytic.line',
            'view_mode': 'list,form',
            'domain': self._get_variable_domain() + [('amount', '<', 0)],
        }


    def action_view_credit_items(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Credit Items',
            'res_model': 'account.analytic.line',
            'view_mode': 'list,form',
            'domain': self._get_variable_domain() + [('amount', '>', 0)],
        }