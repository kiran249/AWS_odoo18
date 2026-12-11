from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import json
from lxml import etree
import json

CEILING_TYPE_SELECTION = [
    ('tax', 'Tax'),
    ('non_tax', 'Non-Tax'),
    ('centrally_managed', 'Centrally Managed Revenues'),
    ('recurrent_expenditure', 'Recurrent Expenditure'),
    ('capital_expenditure', 'Capital Expenditure'),
    ('centrally_managed_expenses', 'Centrally Managed Expenses'),
]

DETAIL_TYPE_SELECTION = [
    ('general', 'General'),
    ('central', 'Central'),
    ('local', 'Local'),
]

YEAR_TYPE_SELECTION = [
    ('current', 'Current FY'),
    ('plus_1', 'FY + 1'),
    ('plus_2', 'FY + 2'),
]
ACCOUNT_PARENT_FIELD = 'parent_id'


class BudgetCeilingTier1(models.Model):
    _name = 'budget.ceiling.tier1'
    _description = 'Budget Ceiling Tier 1'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin', 'statusbar.time.mixin']

    name = fields.Char(string="Reference", readonly=True, copy=False, default="New")
    fiscal_year_id = fields.Many2one('account.fiscal.year', required=True, tracking=True)
    ceiling_type = fields.Selection(CEILING_TYPE_SELECTION, string="Ceiling Type - Config", tracking=True)
    tier_type_id = fields.Many2one('tier.type', string="Tier Type")
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id', readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved')
    ], default='draft', tracking=True)
    line_ids = fields.One2many('budget.ceiling.tier1.line', 'tier1_id', string="Ceiling Lines")

    strategic_ceiling_id = fields.Many2one(
        'budget.strategic.ceiling',
        string="Strategic Ceiling",
        readonly=True
    )

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
        required=True
    )
    ceiling_type_option = fields.Selection(related='budget_ceiling_type_id.type', string="Ceiling Type - Derived", store=True)

    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Organization",
        domain="[('parent_id', '=', False)]",
    )
    show_segment1 = fields.Boolean(
        compute='_compute_show_segment1',
        string="Show Segment 1",
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        string="Segment 1 Domain",
    )

    active = fields.Boolean(string="Active", default=True)

    hide_central = fields.Boolean(compute='_compute_hide_layer_fields')
    hide_local = fields.Boolean(compute='_compute_hide_layer_fields')

    _REVISION_COPY_KEYS = (
        'x_revision_number', 'x_unrevisioned_name',
        'x_current_revision_id', 'x_old_revision_ids',
    )

    def copy(self, default=None):
        default = dict(default or {})
        # Revision: the old record is still active while its copy is created
        # (it is archived right after), so leave it out of the duplicate check.
        if any(key in default for key in self._REVISION_COPY_KEYS) \
                or self.env.context.get('skip_year_unique_check'):
            self = self.with_context(year_unique_exclude_ids=self.ids)
        return super().copy(default)

    def _get_year_duplicate(self, exclude_ids=None):
        """Another ACTIVE T1 ceiling for the same year + organization + ceiling type."""
        self.ensure_one()
        if not self.fiscal_year_id or not self.budget_ceiling_type_id or not self.active:
            return self.browse()
        return self.search([
            ('id', 'not in', ([self._origin.id] if self._origin.id else []) + (exclude_ids or [])),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id),
            ('segment1', '=', self.segment1.id or False),
            ('company_id', '=', self.company_id.id or False),
        ], limit=1)

    def _duplicate_message(self, duplicate):
        self.ensure_one()
        if self.segment1:
            return _(
                "A T1 Ceiling (%(name)s) already exists for organization "
                "%(org)s, ceiling type %(type)s and budget year %(year)s.",
                name=duplicate.name,
                org=self.segment1.display_name,
                type=self.budget_ceiling_type_id.display_name,
                year=self.fiscal_year_id.display_name,
            )
        return _(
            "A T1 Ceiling (%(name)s) already exists for ceiling type "
            "%(type)s and budget year %(year)s.",
            name=duplicate.name,
            type=self.budget_ceiling_type_id.display_name,
            year=self.fiscal_year_id.display_name,
        )

    @api.constrains('fiscal_year_id', 'budget_ceiling_type_id', 'segment1',
                    'company_id', 'active')
    def _check_unique_year_org_type(self):
        exclude_ids = self.env.context.get('year_unique_exclude_ids') or []
        for rec in self:
            duplicate = rec._get_year_duplicate(exclude_ids)
            if duplicate:
                raise ValidationError(rec._duplicate_message(duplicate))

    @api.onchange('fiscal_year_id', 'budget_ceiling_type_id', 'segment1')
    def _onchange_year_org_type_unique(self):
        for rec in self:
            duplicate = rec._get_year_duplicate()
            if duplicate:
                raise ValidationError(rec._duplicate_message(duplicate))

    @api.depends('segment1.is_targeting_central', 'segment1.is_targeting_local')
    def _compute_hide_layer_fields(self):
        for rec in self:
            seg1 = rec.segment1
            central = seg1.is_targeting_central
            local = seg1.is_targeting_local
            # both (or neither) -> show both; otherwise show only the one ticked
            rec.hide_central = bool(local and not central)
            rec.hide_local = bool(central and not local)


    @api.depends('ceiling_type_option')
    def _compute_segment1_domain(self):
        revenue_types = (
            'tax', 'non_tax', 'centrally_managed', 'technical_revenue',
            'extra_budgetary_funds', 'extra_budgetary_funds_revenue',
        )
        expenditure_types = (
            'capital_expenditure', 'recurrent_expenditure',
            'centrally_managed_expenses',
        )
        for rec in self:
            base = [('parent_id', '=', False)]
            if rec.ceiling_type_option in revenue_types:
                base.append(('own_revenue_targets', '=', True))
            elif rec.ceiling_type_option in expenditure_types:
                base.append(('own_expenditure_ceilings', '=', True))
            rec.segment1_domain = str(base)

    @api.depends('ceiling_type_option')
    def _compute_show_segment1(self):
        segment1_types = (
            'tax', 'non_tax', 'centrally_managed', 'technical_revenue',
            'extra_budgetary_funds', 'extra_budgetary_funds_revenue',
            'capital_expenditure', 'recurrent_expenditure',
            'centrally_managed_expenses',
        )
        for rec in self:
            rec.show_segment1 = rec.ceiling_type_option in segment1_types

    line_ids_groups_json = fields.Char(compute='_compute_groups_json', store=False)

    # Column groups for the tbip_header_group widget — defined once, shared across all records
    _LINE_COLS = [
        ["planned_amount", None, "planned_central_amount", None, "planned_local_amount",None],
        ["projected_amount_fy1", None, "projected_central_amount_fy1", None, "projected_local_amount_fy1",None],
        ["projected_amount_fy2", None, "projected_central_amount_fy2", None, "projected_local_amount_fy2",None],
    ]

 

    @api.depends('fiscal_year_id')
    def _compute_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                year = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)
            labels = [str(year), str(year + 1), str(year + 2)] if year else ["FY", "FY+1", "FY+2"]
            rec.line_ids_groups_json = json.dumps([
                {"label": lbl, "columns": cols}
                for lbl, cols in zip(labels, self._LINE_COLS)
            ])

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('budget.ceiling.tier1') or 'New'
        return super().create(vals_list)

    def action_fetch_from_strategic_ceiling(self):

        # if not segment1:
        #     raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
        revenue_types = {
            'tax',
            'non_tax',
            'centrally_managed',
            'technical_revenue',
            'extra_budgetary_funds',
            'extra_budgetary_funds_revenue',
        }
        # Capital, Recurrent and CME are now all entered on the generic
        # strategic.expenditure.ceiling model and fetched the same way.
        strategic_exp_types = {
            'capital_expenditure',
            'recurrent_expenditure',
            'centrally_managed_expenses',
        }
        source_config = {
            'revenue': {
                'model': 'strategic.revenue.targets',
                'parent_type_field': 'ceiling_type',
                'line_fields': {
                    'planned_amount': 'proposed_amount',
                    'planned_central_amount': 'current_central_amt',
                    'planned_local_amount': 'current_local_amt',
                    'projected_amount_fy1': 'proposed_amount_plus1',
                    'projected_central_amount_fy1': 'current_central_amt_plus1',
                    'projected_local_amount_fy1': 'current_local_amt_plus1',
                    'projected_amount_fy2': 'proposed_amount_plus2',
                    'projected_central_amount_fy2': 'current_central_amt_plus2',
                    'projected_local_amount_fy2': 'current_local_amt_plus2',
                },
                'line_field': 'target_line_ids',
                'segment_field': 'segment1',
            },
            'strategic_exp': {
                'model': 'strategic.expenditure.ceiling',
                'parent_type_field': 'ceiling_type',
                'line_fields': {
                    'planned_amount': 'proposed_amount',
                    'planned_central_amount': 'current_central_amt',
                    'planned_local_amount': 'current_local_amt',
                    'projected_amount_fy1': 'proposed_amount_plus1',
                    'projected_central_amount_fy1': 'current_central_amt_plus1',
                    'projected_local_amount_fy1': 'current_local_amt_plus1',
                    'projected_amount_fy2': 'proposed_amount_plus2',
                    'projected_central_amount_fy2': 'current_central_amt_plus2',
                    'projected_local_amount_fy2': 'current_local_amt_plus2',
                },
                'line_field': 'target_line_ids',
                'segment_field': 'segment1',
            },
        }


        for rec in self:
            if not rec.budget_ceiling_type_id:
                raise ValidationError(_("Please select a Ceiling Type."))
            if not rec.segment1:
                raise ValidationError(_("Please select Organization before fetching."))
            ceiling_type_rec = rec.budget_ceiling_type_id
            type_key = ceiling_type_rec.type
            rec.line_ids.unlink()
            if type_key in revenue_types:
                config = source_config['revenue']
            elif type_key in strategic_exp_types:
                config = source_config['strategic_exp']
            else:
                continue
            source_model = self.env[config['model']]
            domain = [('fiscal_year_id', '=', rec.fiscal_year_id.id)]
            if 'parent_type_field' in config:
                domain.append(
                    (config['parent_type_field'], '=', ceiling_type_rec.id)
                )
            source_records = source_model.search(domain)
            if not source_records:
                continue
            source_lines = source_records.mapped(config['line_field'])
            source_lines = source_lines.filtered(
                lambda line: not rec.segment1
                or line[config['segment_field']] == rec.segment1
            )
            if not source_lines:
                continue
            vals_list = []
            for source_line in source_lines:
                vals = {
                    'tier1_id': rec.id,
                    'budget_ceiling_type_id': ceiling_type_rec.id,
                    'ceiling_type': type_key,
                }
                for target_field, source_field in config['line_fields'].items():
                    vals[target_field] = source_line[source_field]
                vals_list.append(vals)
            self.env['budget.ceiling.tier1.line'].create(vals_list)
            rec.strategic_ceiling_id = False
        return True

    @api.depends('ceiling_type_option')
    def _compute_segment1_domain(self):
        revenue_types = ('tax', 'non_tax', 'centrally_managed', 'technical_revenue',
                        'extra_budgetary_funds', 'extra_budgetary_funds_revenue')
        expenditure_types = ('capital_expenditure', 'recurrent_expenditure',
                            'centrally_managed_expenses')
        allowed = self.env.user.allowed_segment1_ids.ids
        for rec in self:
            base = [('block_entries', '=', False)]
            if allowed:
                base.append(('id', 'child_of', allowed))
            if rec.ceiling_type_option in revenue_types:
                base.append(('own_revenue_targets', '=', True))
            elif rec.ceiling_type_option in expenditure_types:
                base.append(('own_expenditure_ceilings', '=', True))
            else:
                base += ['|', ('revenue_tier_type_id.tier', '=', 1),
                            ('tier_type_id.tier', '=', 1)]
            rec.segment1_domain = str(base)

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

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
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids

                node.set("string", plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    continue   # domain comes from segment1_domain in the arch

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                if allowed_ids:
                    node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
                else:
                    node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res


class BudgetCeilingTier1Line(models.Model):
    _name = 'budget.ceiling.tier1.line'
    _description = 'Budget Ceiling Tier 1 Line'
    _rec_name = 'budget_ceiling_type_id'

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
        required=True,
    )
    # ceiling_type_option = fields.Selection(related='budget_ceiling_type_id.type', string="Ceiling Type", store=True)


    tier1_id = fields.Many2one('budget.ceiling.tier1', ondelete='cascade', required=True)
    ceiling_type = fields.Selection(CEILING_TYPE_SELECTION, string="Ceiling Type - Config")
    ceiling_type_code = fields.Selection(
    related='budget_ceiling_type_id.type',
    store=True,
    string="Ceiling Type Code",
    )

    planned_amount = fields.Monetary(string="Planned")
    planned_central_amount = fields.Monetary(string="Central")
    planned_local_amount = fields.Monetary(string="Local")

    projected_amount_fy1 = fields.Monetary(string="Projected FY+1")
    projected_central_amount_fy1 = fields.Monetary(string="Central FY+1")
    projected_local_amount_fy1 = fields.Monetary(string="Local FY+1")

    projected_amount_fy2 = fields.Monetary(string="Projected FY+2")
    projected_central_amount_fy2 = fields.Monetary(string="Central FY+2")
    projected_local_amount_fy2 = fields.Monetary(string="Local FY+2")

    company_id = fields.Many2one(related='tier1_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id', readonly=True)

    # Current FY
    detail_general_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="General Details",
        domain=[('year_type', '=', 'current'), ('detail_type', '=', 'general')]
    )
    detail_central_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="Central Details",
        
        domain=[('year_type', '=', 'current'), ('detail_type', '=', 'central')]
    )
    detail_local_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="Local Details",
        
        domain=[('year_type', '=', 'current'), ('detail_type', '=', 'local')]
    )

    # FY + 1
    detail_general_fy1_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="General FY+1 Details",
       
        domain=[('year_type', '=', 'plus_1'), ('detail_type', '=', 'general')]
    )
    detail_central_fy1_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="Central FY+1 Details",
       
        domain=[('year_type', '=', 'plus_1'), ('detail_type', '=', 'central')]
    )
    detail_local_fy1_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="Local FY+1 Details",
       
        domain=[('year_type', '=', 'plus_1'), ('detail_type', '=', 'local')]
    )

    # FY + 2
    detail_general_fy2_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="General FY+2 Details",
       
        domain=[('year_type', '=', 'plus_2'), ('detail_type', '=', 'general')]
    )
    detail_central_fy2_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="Central FY+2 Details",
        
        domain=[('year_type', '=', 'plus_2'), ('detail_type', '=', 'central')]
    )
    detail_local_fy2_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'tier1_line_id',
        string="Local FY+2 Details",
       
        domain=[('year_type', '=', 'plus_2'), ('detail_type', '=', 'local')]
    )
    active_year_type = fields.Selection(
        [
            ('current', 'Current FY'),
            ('plus_1', 'FY + 1'),
            ('plus_2', 'FY + 2'),
        ],
        string="Active Year",
      
    ) 
    active_detail_type = fields.Selection(
        [
            ('general', 'General'),
            ('central', 'Central'),
            ('local', 'Local'),
        ],
        string="Active Detail Type",
    )
    
    
    # CURRENT FY
    balance_general = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance")
    balance_central = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance Central")
    balance_local = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance Local")
    
    # FY + 1
    balance_general_fy1 = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance FY+1")
    balance_central_fy1 = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance Central FY+1")
    balance_local_fy1 = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance Local FY+1")
    
    # FY + 2
    balance_general_fy2 = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance FY+2")
    balance_central_fy2 = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance Central FY+2")
    balance_local_fy2 = fields.Monetary(compute="_compute_all_balances", store=True,string="Variance Local FY+2")
    
    
    # Current FY
    reserve_general = fields.Monetary(string="Reserve Amount", default=0.0)
    reserve_central = fields.Monetary(string="Reserve Amount Central", default=0.0)
    reserve_local = fields.Monetary(string="Reserve Amount Local", default=0.0)
    
    # FY + 1
    reserve_general_fy1 = fields.Monetary(string="Reserve Amount FY+1", default=0.0)
    reserve_central_fy1 = fields.Monetary(string="Reserve Amount Central FY+1", default=0.0)
    reserve_local_fy1 = fields.Monetary(string="Reserve Amount Local FY+1", default=0.0)
    
    # FY + 2
    reserve_general_fy2 = fields.Monetary(string="Reserve Amount FY+2", default=0.0)
    reserve_central_fy2 = fields.Monetary(string="Reserve Amount Central FY+2", default=0.0)
    reserve_local_fy2 = fields.Monetary(string="Reserve Amount Local FY+2", default=0.0)
    
    # Current FY - Available
    available_general = fields.Monetary(string="Available Amount", compute="_compute_available_amounts", store=True)
    available_central = fields.Monetary(string="Available Amount Central", compute="_compute_available_amounts", store=True)
    available_local = fields.Monetary(string="Available Amount Local", compute="_compute_available_amounts", store=True)
    
    # FY + 1 - Available
    available_general_fy1 = fields.Monetary(string="Available Amount FY+1", compute="_compute_available_amounts", store=True)
    available_central_fy1 = fields.Monetary(string="Available Amount Central FY+1", compute="_compute_available_amounts", store=True)
    available_local_fy1 = fields.Monetary(string="Available Amount Local FY+1", compute="_compute_available_amounts", store=True)
    
    # FY + 2 - Available 
    available_general_fy2 = fields.Monetary(string="Available Amount FY+2", compute="_compute_available_amounts", store=True)
    available_central_fy2 = fields.Monetary(string="Available Amount Central FY+2", compute="_compute_available_amounts", store=True)
    available_local_fy2 = fields.Monetary(string="Available Amount Local FY+2", compute="_compute_available_amounts", store=True)
    
    allocated_general = fields.Monetary(string="Allocated Amount", compute="_compute_allocated_amounts", store=True)
    allocated_central = fields.Monetary(string="Allocated Amount Central", compute="_compute_allocated_amounts",
                                        store=True)
    allocated_local = fields.Monetary(string="Allocated Amount Local", compute="_compute_allocated_amounts", store=True)

    # FY + 1 - Allocated
    allocated_general_fy1 = fields.Monetary(string="Allocated Amount FY+1", compute="_compute_allocated_amounts",
                                            store=True)
    allocated_central_fy1 = fields.Monetary(string="Allocated Amount Central FY+1",
                                            compute="_compute_allocated_amounts", store=True)
    allocated_local_fy1 = fields.Monetary(string="Allocated Amount Local FY+1", compute="_compute_allocated_amounts",
                                          store=True)

    # FY + 2 - Allocated
    allocated_general_fy2 = fields.Monetary(string="Allocated Amount FY+2", compute="_compute_allocated_amounts",
                                            store=True)
    allocated_central_fy2 = fields.Monetary(string="Allocated Amount Central FY+2",
                                            compute="_compute_allocated_amounts", store=True)
    allocated_local_fy2 = fields.Monetary(string="Allocated Amount Local FY+2", compute="_compute_allocated_amounts",
                                          store=True)
    
    tier_type=fields.Selection([
        ('general', 'General'),
        ('central', 'Central'),
        ('local', 'Local')
    ])

    detail_groups_json_current = fields.Char(compute='_compute_detail_groups_json', store=False)
    detail_groups_json_fy1 = fields.Char(compute='_compute_detail_groups_json', store=False)
    detail_groups_json_fy2 = fields.Char(compute='_compute_detail_groups_json', store=False)

    _PREV_YEAR_COLS = ["prev_year_commit_total", "prev_year_encum_total"]

    @api.depends('tier1_id.fiscal_year_id')
    def _compute_detail_groups_json(self):
        for rec in self:
            fy = rec.tier1_id.fiscal_year_id
            year = fy.date_from.year if fy and fy.date_from else (fy.date_to.year if fy and fy.date_to else None)

            def make_json(target_year):
                label = str(target_year - 1) if target_year else "Prior Year"
                return json.dumps([{"label": label, "columns": self._PREV_YEAR_COLS}])

            rec.detail_groups_json_current = make_json(year)
            rec.detail_groups_json_fy1 = make_json(year + 1 if year else None)
            rec.detail_groups_json_fy2 = make_json(year + 2 if year else None)

    @api.depends(
        'available_general', 'available_central', 'available_local',
        'available_general_fy1', 'available_central_fy1', 'available_local_fy1',
        'available_general_fy2', 'available_central_fy2', 'available_local_fy2',
        'balance_general', 'balance_central', 'balance_local',
        'balance_general_fy1', 'balance_central_fy1', 'balance_local_fy1',
        'balance_general_fy2', 'balance_central_fy2', 'balance_local_fy2',
    )
    def _compute_allocated_amounts(self):
        for rec in self:
            rec.allocated_general = rec.available_general - rec.balance_general
            rec.allocated_central = rec.available_central - rec.balance_central
            rec.allocated_local = rec.available_local - rec.balance_local

            rec.allocated_general_fy1 = rec.available_general_fy1 - rec.balance_general_fy1
            rec.allocated_central_fy1 = rec.available_central_fy1 - rec.balance_central_fy1
            rec.allocated_local_fy1 = rec.available_local_fy1 - rec.balance_local_fy1

            rec.allocated_general_fy2 = rec.available_general_fy2 - rec.balance_general_fy2
            rec.allocated_central_fy2 = rec.available_central_fy2 - rec.balance_central_fy2
            rec.allocated_local_fy2 = rec.available_local_fy2 - rec.balance_local_fy2
    
    
    @api.depends(
        'planned_amount', 'planned_central_amount', 'planned_local_amount',
        'projected_amount_fy1', 'projected_central_amount_fy1', 'projected_local_amount_fy1',
        'projected_amount_fy2', 'projected_central_amount_fy2', 'projected_local_amount_fy2',
        'reserve_general', 'reserve_central', 'reserve_local',
        'reserve_general_fy1', 'reserve_central_fy1', 'reserve_local_fy1',
        'reserve_general_fy2', 'reserve_central_fy2', 'reserve_local_fy2',
    )
    def _compute_available_amounts(self):
        for rec in self:
            # Current FY
            rec.available_general = rec.planned_amount - rec.reserve_general
            rec.available_central = rec.planned_central_amount - rec.reserve_central
            rec.available_local = rec.planned_local_amount - rec.reserve_local
    
            # FY + 1
            rec.available_general_fy1 = rec.projected_amount_fy1 - rec.reserve_general_fy1
            rec.available_central_fy1 = rec.projected_central_amount_fy1 - rec.reserve_central_fy1
            rec.available_local_fy1 = rec.projected_local_amount_fy1 - rec.reserve_local_fy1
    
            # FY + 2
            rec.available_general_fy2 = rec.projected_amount_fy2 - rec.reserve_general_fy2
            rec.available_central_fy2 = rec.projected_central_amount_fy2 - rec.reserve_central_fy2
            rec.available_local_fy2 = rec.projected_local_amount_fy2 - rec.reserve_local_fy2

    _AVAILABLE_FIELD_MAP = {
        ('general', 'current'): 'available_general',
        ('central', 'current'): 'available_central',
        ('local',   'current'): 'available_local',
        ('general', 'plus_1'):  'available_general_fy1',
        ('central', 'plus_1'):  'available_central_fy1',
        ('local',   'plus_1'):  'available_local_fy1',
        ('general', 'plus_2'):  'available_general_fy2',
        ('central', 'plus_2'):  'available_central_fy2',
        ('local',   'plus_2'):  'available_local_fy2',
    }

    _RESCALE_TRIGGER_FIELDS = {
        'planned_amount', 'planned_central_amount', 'planned_local_amount',
        'projected_amount_fy1', 'projected_central_amount_fy1', 'projected_local_amount_fy1',
        'projected_amount_fy2', 'projected_central_amount_fy2', 'projected_local_amount_fy2',
        'reserve_general', 'reserve_central', 'reserve_local',
        'reserve_general_fy1', 'reserve_central_fy1', 'reserve_local_fy1',
        'reserve_general_fy2', 'reserve_central_fy2', 'reserve_local_fy2',
    }

    def write(self, vals):
        res = super().write(vals)
        if self._RESCALE_TRIGGER_FIELDS & set(vals.keys()):
            for line in self:
                line._rescale_children_from_percent()
        return res

    def _rescale_children_from_percent(self):
        self.ensure_one()
        children = self.env['budget.ceiling.tier1.detail'].search([
            ('tier1_line_id', '=', self.id),
            ('proposed_percent', '!=', 0),
        ])
        for child in children:
            avail_field = self._AVAILABLE_FIELD_MAP.get(
                (child.detail_type, child.year_type)
            )
            if not avail_field:
                continue
            new_amount = ((self[avail_field] or 0.0) * child.proposed_percent) / 100.0
            if child.planned_amount != new_amount:
                child.with_context(skip_percent_sync=True).planned_amount = new_amount
    
    
    
    @api.depends(
        'available_general', 'available_central', 'available_local',
        'available_general_fy1', 'available_central_fy1', 'available_local_fy1',
        'available_general_fy2', 'available_central_fy2', 'available_local_fy2',
        'detail_general_ids.planned_amount',
        'detail_central_ids.planned_amount',
        'detail_local_ids.planned_amount',
        'detail_general_fy1_ids.planned_amount',
        'detail_central_fy1_ids.planned_amount',
        'detail_local_fy1_ids.planned_amount',
        'detail_general_fy2_ids.planned_amount',
        'detail_central_fy2_ids.planned_amount',
        'detail_local_fy2_ids.planned_amount',
    )
    def _compute_all_balances(self):
        for rec in self:
            # Current FY
            rec.balance_general = rec.available_general - sum(rec.detail_general_ids.mapped('planned_amount'))
            rec.balance_central = rec.available_central - sum(rec.detail_central_ids.mapped('planned_amount'))
            rec.balance_local = rec.available_local - sum(rec.detail_local_ids.mapped('planned_amount'))
    
            # FY + 1
            rec.balance_general_fy1 = rec.available_general_fy1 - sum(rec.detail_general_fy1_ids.mapped('planned_amount'))
            rec.balance_central_fy1 = rec.available_central_fy1 - sum(rec.detail_central_fy1_ids.mapped('planned_amount'))
            rec.balance_local_fy1 = rec.available_local_fy1 - sum(rec.detail_local_fy1_ids.mapped('planned_amount'))
    
            # FY + 2
            rec.balance_general_fy2 = rec.available_general_fy2 - sum(rec.detail_general_fy2_ids.mapped('planned_amount'))
            rec.balance_central_fy2 = rec.available_central_fy2 - sum(rec.detail_central_fy2_ids.mapped('planned_amount'))
            rec.balance_local_fy2 = rec.available_local_fy2 - sum(rec.detail_local_fy2_ids.mapped('planned_amount'))
        
    
    
    @api.constrains(
    'available_general', 'available_general_fy1', 'available_general_fy2',
    'detail_general_ids', 'detail_general_ids.planned_amount',
    'detail_general_fy1_ids', 'detail_general_fy1_ids.planned_amount',
    'detail_general_fy2_ids', 'detail_general_fy2_ids.planned_amount',
    )
    def _check_planned_amount_limit(self):
        for rec in self:
            total = sum(rec.detail_general_ids.mapped('planned_amount'))
            total_fy1 = sum(rec.detail_general_fy1_ids.mapped('planned_amount'))
            total_fy2 = sum(rec.detail_general_fy2_ids.mapped('planned_amount'))
    
            if total > rec.available_general:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
            if total_fy1 > rec.available_general_fy1:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
            if total_fy2 > rec.available_general_fy2:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
    
    
    @api.constrains(
        'available_central', 'available_central_fy1', 'available_central_fy2',
        'detail_central_ids', 'detail_central_ids.planned_amount',
        'detail_central_fy1_ids', 'detail_central_fy1_ids.planned_amount',
        'detail_central_fy2_ids', 'detail_central_fy2_ids.planned_amount',
    )
    def _check_central_amount_limit(self):
        for rec in self:
            total = sum(rec.detail_central_ids.mapped('planned_amount'))
            total_fy1 = sum(rec.detail_central_fy1_ids.mapped('planned_amount'))
            total_fy2 = sum(rec.detail_central_fy2_ids.mapped('planned_amount'))
    
            if total > rec.available_central:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
            if total_fy1 > rec.available_central_fy1:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
            if total_fy2 > rec.available_central_fy2:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
    
    
    @api.constrains(
        'available_local', 'available_local_fy1', 'available_local_fy2',
        'detail_local_ids', 'detail_local_ids.planned_amount',
        'detail_local_fy1_ids', 'detail_local_fy1_ids.planned_amount',
        'detail_local_fy2_ids', 'detail_local_fy2_ids.planned_amount',
    )
    def _check_local_amount_limit(self):
        for rec in self:
            total = sum(rec.detail_local_ids.mapped('planned_amount'))
            total_fy1 = sum(rec.detail_local_fy1_ids.mapped('planned_amount'))
            total_fy2 = sum(rec.detail_local_fy2_ids.mapped('planned_amount'))
    
            if total > rec.available_local:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
            if total_fy1 > rec.available_local_fy1:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
            if total_fy2 > rec.available_local_fy2:
                raise ValidationError(_("Proposed Amount Exceeds Available Amount"))
                    
    
    

    def action_load_data(self):
        self.ensure_one()

        year_type = self.env.context.get('active_year_type', 'current')
        detail_type = self.env.context.get('active_detail_type', 'general')

        TierType = self.env['tier.type']

        if detail_type == 'central':
            tier_types = TierType.search([('tier', '=', 1), ('layer', '=', 'central')])
        elif detail_type == 'local':
            tier_types = TierType.search([('tier', '=', 1), ('layer', '=', 'local')])
        elif detail_type == 'general':
            tier_types = TierType.search([('tier', '=', 1), ('layer', 'in', ['central', 'local'])])
        else:
            raise UserError(_("Invalid detail type."))

        if not tier_types:
            raise UserError(_(
                "No Tier Type found for Tier 1 and detail type '%s'. "
                "Please configure it first."
            ) % detail_type.capitalize())

        allowed_segments = self.env.user.allowed_segment1_ids
        ceiling_type = self.budget_ceiling_type_id.type
        default_segment2_id = self.env['ir.config_parameter'].sudo().get_param(
            'tbip_budget_control.segment2'
        )
        default_segment2_id = int(default_segment2_id) if default_segment2_id and default_segment2_id.isdigit() else False

        expenditure_types = (
            'recurrent_expenditure',
            'capital_expenditure',
            'centrally_managed_expenses',
        )

        if ceiling_type in ('recurrent_expenditure', 'capital_expenditure', 'centrally_managed_expenses'):
            tier_type_field = 'tier_type_id'
        else:
            tier_type_field = 'revenue_tier_type_id'

        domain = [
            (tier_type_field, 'in', tier_types.ids),
            ('block_entries', '=', False),
        ]

        # Restrict to parent segment1 + its descendants ONLY for non-expenditure ceilings

        # Apply user restriction only if values exist
        if allowed_segments:
            domain.append(('id', 'child_of', allowed_segments.ids))

        segments = self.env['account.analytic.account'].search(domain)

        if not segments:
            raise UserError(_(
                "No organizations found for the selected Tier Type configuration."
            ))

        existing = self.env['budget.ceiling.tier1.detail'].search([
            ('tier1_line_id', '=', self.id),
            ('year_type', '=', year_type),
            ('detail_type', '=', detail_type),
        ])
        existing.unlink()

        vals_list = [{
            'tier1_line_id': self.id,
            'segment1': seg.id,
            'segment2': default_segment2_id,
            'year_type': year_type,
            'detail_type': detail_type,
            'planned_amount': 0.0,
            'budget_ceiling_type_id': self.budget_ceiling_type_id.id,
            'tier_type': self.tier_type,
        } for seg in segments]

        self.env['budget.ceiling.tier1.detail'].create(vals_list)
        return True
        
    
    # def _open_detail_view(self, detail_type, year_type):
    #     self.ensure_one()
    #
    #     # if self.budget_ceiling_type_id.type == 'tax' and detail_type != 'general':
    #     #     raise UserError(_("Central and Local details are not applicable for Tax."))
    #
    #     # Persist the selected context
    #     self.write({
    #         'active_year_type': year_type,
    #         'active_detail_type': detail_type,
    #     })
    #
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': _('Ceiling Details'),
    #         'res_model': 'budget.ceiling.tier1.line',
    #         'view_mode': 'form',
    #         'res_id': self.id,
    #         'view_id': self.env.ref(
    #             'tbip_budget_control.view_budget_ceiling_tier1_line_form'
    #         ).id,
    #         'target': 'current',
    #         'context': {
    #             'active_year_type': year_type,
    #             'active_detail_type': detail_type,
    #         },
    #     }
    
    def _open_detail_view(self, detail_type, year_type):
        self.ensure_one()
    
        action_map = {
            ('general', 'current'): 'tbip_budget_control.action_tier1_line_general_current',
            ('central', 'current'): 'tbip_budget_control.action_tier1_line_central_current',
            ('local',   'current'): 'tbip_budget_control.action_tier1_line_local_current',
            ('general', 'plus_1'):  'tbip_budget_control.action_tier1_line_general_fy1',
            ('central', 'plus_1'):  'tbip_budget_control.action_tier1_line_central_fy1',
            ('local',   'plus_1'):  'tbip_budget_control.action_tier1_line_local_fy1',
            ('general', 'plus_2'):  'tbip_budget_control.action_tier1_line_general_fy2',
            ('central', 'plus_2'):  'tbip_budget_control.action_tier1_line_central_fy2',
            ('local',   'plus_2'):  'tbip_budget_control.action_tier1_line_local_fy2',
        }
    
        # action = self.env.ref(action_map[(detail_type, year_type)]).read()[0]
        action = self.env['ir.actions.act_window']._for_xml_id(action_map[(detail_type, year_type)])

        action['res_id'] = self.id
        return action

    # Button Actions
    def action_open_general_details(self):
        return self._open_detail_view('general', 'current')

    def action_open_central_details(self):
        return self._open_detail_view('central', 'current')

    def action_open_local_details(self):
        return self._open_detail_view('local', 'current')

    # FY + 1
    def action_open_general_details_fy1(self):
        return self._open_detail_view('general', 'plus_1')

    def action_open_central_details_fy1(self):
        return self._open_detail_view('central', 'plus_1')

    def action_open_local_details_fy1(self):
        return self._open_detail_view('local', 'plus_1')

    # FY + 2
    def action_open_general_details_fy2(self):
        return self._open_detail_view('general', 'plus_2')

    def action_open_central_details_fy2(self):
        return self._open_detail_view('central', 'plus_2')

    def action_open_local_details_fy2(self):
        return self._open_detail_view('local', 'plus_2')
    

    def _get_year_from_type(self, base_year, year_type):
        if year_type == 'current':
            return base_year
        elif year_type == 'plus_1':
            return base_year + 1
        elif year_type == 'plus_2':
            return base_year + 2
        return base_year

    def action_export_template(self):
        self.ensure_one()

        import io
        import base64
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, Protection
        from openpyxl.utils import get_column_letter

        year_type = self.env.context.get('active_year_type') or self.active_year_type or 'current'
        detail_type = self.env.context.get('active_detail_type') or self.active_detail_type or 'general'

        details = self.env['budget.ceiling.tier1.detail'].search([
            ('tier1_line_id', '=', self.id),
            ('year_type', '=', year_type),
            ('detail_type', '=', detail_type),
        ])

        if not details:
            raise UserError(_('No detail records found for the active view. Load organizations first.'))

        # =========================
        # YEAR LOGIC
        # =========================
        fy = self.tier1_id.fiscal_year_id
        base_year = None

        if fy:
            base_year = fy.date_from.year if fy.date_from else (
                fy.date_to.year if fy.date_to else None
            )

        computed_year = self._get_year_from_type(base_year, year_type) if base_year else None
        year_label = str(computed_year) if computed_year else 'FY'

        # =========================
        # EXCEL SETUP
        # =========================
        wb = Workbook()
        ws = wb.active
        ws.title = 'Ceiling Tier1 Details'

        header_font = Font(bold=True, color='FFFFFF', size=11)
        header_fill = PatternFill(start_color='4472C4', fill_type='solid')

        locked_font = Font(color='1F3864')
        locked_fill = PatternFill(start_color='E2EFDA', fill_type='solid')

        edit_fill = PatternFill(start_color='FFFDE7', fill_type='solid')

        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )

        center = Alignment(horizontal='center')
        left = Alignment(horizontal='left')
        right = Alignment(horizontal='right')

        # =========================
        # HEADERS
        # =========================
        headers = [
            'Org Code', 'Organization',
            'Source of Fund Code', 'Source of Fund',
            'Geo-Location Code', 'Geo-Location',
            f'{year_label} Proposed Amount',
        ]

        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = thin_border

        ws.row_dimensions[1].height = 22

        # =========================
        # DATA
        # =========================
        for row_idx, det in enumerate(details, 2):
            s1 = det.segment1
            s5 = det.segment5
            s4 = det.segment4

            row_data = [
                s1.code if s1 else '',
                s1.name if s1 else '',
                s5.code if s5 else '',
                s5.name if s5 else '',
                s4.code if s4 else '',
                s4.name if s4 else '',
                det.planned_amount or 0.0,
            ]

            for col, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                cell.border = thin_border

                if col < 7:
                    cell.font = locked_font
                    cell.fill = locked_fill
                    cell.alignment = left
                    cell.protection = Protection(locked=True)
                else:
                    cell.fill = edit_fill
                    cell.alignment = right
                    cell.number_format = '#,##0.00'
                    cell.protection = Protection(locked=False)

        # =========================
        # AUTO COLUMN WIDTH (FIX)
        # =========================
        for col in ws.columns:
            max_length = 0
            col_letter = get_column_letter(col[0].column)

            for cell in col:
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except:
                    pass

            adjusted_width = max_length + 4
            if adjusted_width > 50:
                adjusted_width = 50

            ws.column_dimensions[col_letter].width = adjusted_width

        # =========================
        # FILTER + FREEZE
        # =========================
        ws.auto_filter.ref = f"A1:G{len(details) + 1}"
        ws.freeze_panes = 'A2'

        # =========================
        # INSTRUCTIONS
        # =========================
        note_row = len(details) + 3

        ws.cell(note_row, 1, 'INSTRUCTIONS:').font = Font(bold=True, color='4472C4')

        instructions = [
            'Enter numeric values only in the highlighted (yellow) cells.',
            'Green cells are reference data — do not modify them.',
            'Org Code in column A must not be changed (used for import matching).',
            'Only numeric values accepted. Text or special characters will cause import errors.',
            f'Data: {self.ceiling_type} | {year_type} | {detail_type} | FY: {computed_year}',
        ]

        for i, text in enumerate(instructions):
            ws.cell(note_row + 1 + i, 1, f'• {text}')

        # =========================
        # LOCK SHEET
        # =========================
        ws.protection.sheet = True

        # =========================
        # SAVE FILE
        # =========================
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        file_data = base64.b64encode(buf.read())

        safe_name = (self.tier1_id.display_name or 'Tier1').replace('/', '_')
        fname = f'Tier1_Ceilings_{safe_name}.xlsx'

        attachment = self.env['ir.attachment'].create({
            'name': fname,
            'type': 'binary',
            'datas': file_data,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    def action_open_import_tier1_wizard(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Ceiling Tier1 Details'),
            'res_model': 'budget.ceiling.tier1.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_tier1_line_id': self.id,
                'default_year_type': self.env.context.get('active_year_type') or self.active_year_type or 'current',
                'default_detail_type': self.env.context.get(
                    'active_detail_type') or self.active_detail_type or 'general',
            }
        }

    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
    
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
    
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
    
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
    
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
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                # if field_name == 'segment1':
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_ids}),"
                #         f"('tier_type_id.tier','=',1),"
                #         f"('block_entries','=',False)]"
                #         )
                # else:
                #     # if allowed_ids:
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_ids}),"
                #
                #         f"('block_entries','=',False)]"
                #     )
                #     # else:
                #     #     node.set(
                #     #         "domain",
                #     #         "[('block_entries','=',False)]"
                #     #     )
                if field_name == 'segment1':
                    if node.get('domain'):
                        continue
                    if allowed_ids:
                        domain = [
                            ('id', 'child_of', allowed_ids),
                            ('tier_type_id.tier', '=', 1),
                            ('block_entries', '=', False),
                        ]
                    else:
                        domain = [
                            ('plan_id', '=', plan.id),
                            ('tier_type_id.tier', '=', 1),
                            ('block_entries', '=', False),
                        ]
                else:
                    if allowed_ids:
                        node.set(
                            "domain",
                            f"[('id','child_of',{allowed_ids}),"
                            f"('block_entries','=',False)]"
                        )
                    else:
                        node.set(
                            "domain",
                            f"[('plan_id','=',{plan.id}),"
                            f"('block_entries','=',False)]"
                        )
    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
        return res


class BudgetCeilingTier1Detail(models.Model):
    _name = 'budget.ceiling.tier1.detail'
    _description = 'Budget Ceiling Tier 1 Detail'
    _rec_name = 'segment1'

    tier1_line_id = fields.Many2one(
        'budget.ceiling.tier1.line',
        string="Tier 1 Line",
        required=True,
        ondelete='cascade'
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Organization (Segment1)",
        required=True
    )
    segment2 = fields.Many2one('account.analytic.account',string="Segment2")
    segment3 = fields.Many2one('account.analytic.account',string="Segment3")
    segment4 = fields.Many2one('account.analytic.account',string="Segment4")
    segment5 = fields.Many2one('account.analytic.account',string="Segment5")
    segment6 = fields.Many2one('account.analytic.account',string="Segment6")
    segment7 = fields.Many2one('account.analytic.account',string="Segment7")
    segment8 = fields.Many2one('account.analytic.account',string="Segment8")
    segment9 = fields.Many2one('account.analytic.account',string="Segment9")
    segment10 = fields.Many2one('account.analytic.account',string="Segment10")

    year_type = fields.Selection(
        [
            ('current', 'Current FY'),
            ('plus_1', 'FY + 1'),
            ('plus_2', 'FY + 2'),
        ],
        string="Year Type",
        required=True
    )

    detail_type = fields.Selection(
        [
            ('general', 'General'),
            ('central', 'Central'),
            ('local', 'Local'),
        ],
        string="Detail Type",
        required=True
    )

    planned_amount = fields.Monetary(string="Proposed Amount")
    variance = fields.Monetary(
    string="Variance",
    compute="_compute_variance",
    store=True,
    )

    proposed_percent = fields.Float(
    string=_("% of Available"),
    help=_("Percentage of the parent line's Available Amount. "
           "Auto-fills Proposed Amount when set, and auto-recomputes "
           "when Proposed Amount or the parent's Available changes."),
)

    company_id = fields.Many2one(
        related='tier1_line_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id',
        readonly=True
    )
    account_detail_ids = fields.One2many(
        'budget.ceiling.tier1.detail.account',
        'detail_id',
        string="Accounts"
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
        string="Ceiling Type - Config",
        store=True
    )

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',related="tier1_line_id.budget_ceiling_type_id",
        string="Ceiling Type",store=True)
    
    fiscal_year_id = fields.Many2one(
	    related='tier1_line_id.tier1_id.fiscal_year_id',
	    store=True, readonly=True, string="Fiscal Year"
	)
    tier_type=fields.Selection([
        ('general', 'General'),
        ('central', 'Central'),
        ('local', 'Local')
    ])
    
    planned_amount_current=fields.Monetary(related="tier1_line_id.planned_amount",store=True)
    projected_amount_fy1=fields.Monetary(related="tier1_line_id.projected_amount_fy1",store=True)
    projected_amount_fy2=fields.Monetary(related="tier1_line_id.projected_amount_fy2",store=True)
    
    planned_central_amount=fields.Monetary(related="tier1_line_id.planned_central_amount",store=True)
    planned_local_amount=fields.Monetary(related="tier1_line_id.planned_local_amount",store=True)
    projected_central_amount_fy1=fields.Monetary(related="tier1_line_id.projected_central_amount_fy1",store=True)
    projected_local_amount_fy1=fields.Monetary(related="tier1_line_id.projected_local_amount_fy1",store=True)
    projected_central_amount_fy2=fields.Monetary(related="tier1_line_id.projected_central_amount_fy2",store=True)
    projected_local_amount_fy2=fields.Monetary(related="tier1_line_id.projected_local_amount_fy2",store=True)
    
    
    label_planned_amount_current=fields.Char(compute="_compute_fy_labels")
    label_projected_amount_fy1 = fields.Char(compute="_compute_fy_labels")
    label_projected_amount_fy2 = fields.Char(compute="_compute_fy_labels")
    
    budget_circular_id = fields.Many2one(
    'budget.circular',
    string='Budget Circular'
    )
    
    ceiling_type_code = fields.Selection(
    related='budget_ceiling_type_id.type',
    store=True,
    string='Ceiling Type Code'
    )

    prev_year_commit_total = fields.Monetary(
        string="Obligations Amount",
        compute="_compute_prev_year_totals",
        store=True,
    )
    prev_year_encum_total = fields.Monetary(
        string="Commitment Amount",
        compute="_compute_prev_year_totals",
        store=True,
    )

    previous_planned = fields.Monetary(
    string="Previous Planned",
    compute="_compute_previous_revenue_amounts",
    store=True,
    )
    previous_actual = fields.Monetary(
        string="Previous Actual",
        compute="_compute_previous_revenue_amounts",
        store=True,
    )
    label_previous_planned = fields.Char(compute='_compute_previous_revenue_labels', store=False)
    label_previous_actual = fields.Char(compute='_compute_previous_revenue_labels', store=False)

    label_prev_year_commit_total = fields.Char(compute='_compute_prev_year_labels', store=False)
    label_prev_year_encum_total = fields.Char(compute='_compute_prev_year_labels', store=False)

    account_detail_row_col_count = fields.Integer(
        compute='_compute_account_detail_row_col_count', store=False
    )

    account_detail_groups_json = fields.Char(compute='_compute_account_detail_groups_json', store=False)



    segment1_domain = fields.Char(
    compute='_compute_segment1_domain',
    )

    state = fields.Selection(
        related='tier1_line_id.tier1_id.state',
        store=True, readonly=True, string="Status"
    )


    @api.depends('fiscal_year_id', 'year_type')
    def _compute_previous_revenue_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            base_year = None
            if fy:
                base_year = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)
            offset = {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(rec.year_type, 0)
            prev_year = base_year + offset - 1 if base_year else None
            rec.label_previous_planned = _("%s Planned") % prev_year if prev_year else _("Prior Year Planned")
            rec.label_previous_actual = _("%s Actual") % prev_year if prev_year else _("Prior Year Actual")

    @api.depends(
    'account_detail_ids.planned',
    'account_detail_ids.actual',
    )
    def _compute_previous_revenue_amounts(self):
        for rec in self:
            rec.previous_planned = sum(rec.account_detail_ids.mapped('planned'))
            rec.previous_actual = sum(rec.account_detail_ids.mapped('actual'))
    
    @api.depends(
        'detail_type',
        'tier1_line_id.budget_ceiling_type_id.type',
    )
    def _compute_segment1_domain(self):
        TierType = self.env['tier.type']
        allowed = self.env.user.allowed_segment1_ids.ids
        expenditure_types = (
            'recurrent_expenditure', 'capital_expenditure',
            'centrally_managed_expenses',
        )
        for rec in self:
            base = [('block_entries', '=', False)]
            if allowed:
                base.append(('id', 'child_of', allowed))

            # Same layer resolution as action_load_data
            if rec.detail_type == 'central':
                tt = TierType.search([('tier', '=', 1), ('layer', '=', 'central')])
            elif rec.detail_type == 'local':
                tt = TierType.search([('tier', '=', 1), ('layer', '=', 'local')])
            elif rec.detail_type == 'general':
                tt = TierType.search([('tier', '=', 1), ('layer', 'in', ['central', 'local'])])
            else:
                tt = TierType.browse()

            # Same field resolution as action_load_data
            ctype = rec.tier1_line_id.budget_ceiling_type_id.type
            tier_field = 'tier_type_id' if ctype in expenditure_types else 'revenue_tier_type_id'

            base.append((tier_field, 'in', tt.ids))
            rec.segment1_domain = str(base)


    @api.depends('fiscal_year_id', 'year_type')
    def _compute_prev_year_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            base_year = None
            if fy:
                if fy.date_from:
                    base_year = fy.date_from.year
                elif fy.date_to:
                    base_year = fy.date_to.year
            offset = {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(rec.year_type, 0)
            prev_year = base_year + offset - 1 if base_year else None
            rec.label_prev_year_commit_total = f"{prev_year} Obligations Amount" if prev_year else "Prior Year Obligations Amount"
            rec.label_prev_year_encum_total = f"{prev_year} Commitment Amount" if prev_year else "Prior Year Commitment Amount"

    @api.depends('fiscal_year_id', 'year_type')
    def _compute_account_detail_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            base_year = fy.date_from.year if fy and fy.date_from else (
                fy.date_to.year if fy and fy.date_to else None
            )
            offset = {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(rec.year_type, 0)
            target_year = base_year + offset if base_year else None
            label = str(target_year - 1) if target_year else "Prior Year"
            rec.account_detail_groups_json = json.dumps([
                {"label": label, "columns": ["prev_year_commit", "prev_year_encum"]}
            ])

    @api.depends()
    def _compute_account_detail_row_col_count(self):
        # Count of "left" columns before the grouped prev-year pair:
        # visible segment columns (based on active analytic plans) + account_id + planned_amount
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        visible_segments = 0
        for i in range(1, 11):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', f'segment{i}')], limit=1
            )
            if plan and plan in company_allowed_plans:
                visible_segments += 1

        for rec in self:
            # visible segments + account_id + planned_amount
            rec.account_detail_row_col_count = visible_segments + 2

    @api.depends(
        'account_detail_ids.prev_year_commit',
        'account_detail_ids.prev_year_encum',
    )
    def _compute_prev_year_totals(self):
        for rec in self:
            rec.prev_year_commit_total = sum(rec.account_detail_ids.mapped('prev_year_commit'))
            rec.prev_year_encum_total = sum(rec.account_detail_ids.mapped('prev_year_encum'))

    def action_fetch_prev_year_amounts(self):
        """Convenience: trigger the fetch for every account line under this detail."""
        self.mapped('account_detail_ids').action_fetch_prev_year_amounts()
        return True 
    
    def action_fetch_planned_actual(self):
        """Convenience: trigger planned/actual fetch for every account line."""
        self.mapped('account_detail_ids').action_fetch_planned_actual()
        return True
    
    
    
    
    @api.depends('fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:                  
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                     year = fy.date_to.year
                
                
            rec.label_planned_amount_current = f"{year}" if year else "FY"
            rec.label_projected_amount_fy1 = f"{year + 1}" if year else "FY+1"
            rec.label_projected_amount_fy2 = f"{year + 2}" if year else "FY+2"
        
        
        
        

    @api.constrains('planned_amount', 'account_detail_ids', 'account_detail_ids.planned_amount')
    def _check_planned_amount_limit(self):
        for rec in self:       
            total = sum(rec.account_detail_ids.mapped('planned_amount')) 
            if total > rec.planned_amount:
                raise ValidationError(
                    _("Proposed Amount Exceed") 
                    
                )
                
    @api.depends(
    'planned_amount',
    'account_detail_ids.planned_amount'
    )
    def _compute_variance(self):
        for rec in self:
    
            planned = rec.planned_amount or 0.0
    
            total_accounts = 0.0
            for line in rec.account_detail_ids:
                total_accounts += line.planned_amount or 0.0
    
            
            rec.variance = planned - total_accounts

    @api.onchange('proposed_percent')
    def _onchange_proposed_percent(self):
        for rec in self:
            if not rec.proposed_percent:
                # 0 means "manual mode" — don't touch planned_amount
                continue
            line = rec.tier1_line_id
            avail_field = line._AVAILABLE_FIELD_MAP.get(
                (rec.detail_type, rec.year_type)
            ) if line else None
            if not avail_field:
                continue
            available = line[avail_field] or 0.0
            rec.planned_amount = (available * rec.proposed_percent) / 100.0

    @api.onchange('planned_amount')
    def _onchange_planned_amount_sync_percent(self):
        for rec in self:
            line = rec.tier1_line_id
            avail_field = line._AVAILABLE_FIELD_MAP.get(
                (rec.detail_type, rec.year_type)
            ) if line else None
            available = (line[avail_field] or 0.0) if avail_field else 0.0
            rec.proposed_percent = (
                (rec.planned_amount or 0.0) * 100.0 / available
            ) if available else 0.0

    def write(self, vals):
        if self.env.context.get('skip_percent_sync'):
            return super().write(vals)
        if 'planned_amount' in vals and 'proposed_percent' not in vals:
            res = super().write(vals)
            for rec in self:
                line = rec.tier1_line_id
                avail_field = line._AVAILABLE_FIELD_MAP.get(
                    (rec.detail_type, rec.year_type)
                ) if line else None
                available = (line[avail_field] or 0.0) if avail_field else 0.0
                new_pct = (
                    (rec.planned_amount or 0.0) * 100.0 / available
                ) if available else 0.0
                if rec.proposed_percent != new_pct:
                    super(type(rec), rec.with_context(skip_percent_sync=True)).write(
                        {'proposed_percent': new_pct}
                    )
            return res
        return super().write(vals)
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        # ── Build a lookup: field_name → plan (only for active plans) ──────────
        segment_plan_map = {}
        for plan in company_allowed_plans:
            seg = getattr(plan, 'segments', None)
            if seg and seg.startswith('segment'):
                segment_plan_map[seg] = plan

        # ── LIST / FORM: hide inactive columns, rename active ones ─────────────
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

            try:
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = segment_plan_map.get(field_name)

                if not plan:
                    # Hide inactive segment columns
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                # Rename to plan name
                node.set("string", plan.name or field_name.capitalize())

                # Apply user-scoped domain
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                # if field_name == 'segment1':
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_ids}),"
                #         f"('tier_type_id.tier','=',1),"
                #         f"('block_entries','=',False)]"
                #     )
                # else:
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_ids}),"
                #         f"('block_entries','=',False)]"
                #     )
                if field_name == 'segment1':
                    if allowed_ids:
                        domain = [
                            ('id', 'child_of', allowed_ids),
                            ('tier_type_id.tier', '=', 1),
                            ('block_entries', '=', False),
                        ]
                    else:
                        domain = [
                            ('plan_id', '=', plan.id),
                            ('tier_type_id.tier', '=', 1),
                            ('block_entries', '=', False),
                        ]
                else:
                    if allowed_ids:
                        domain = [
                            ('id', 'child_of', allowed_ids),
                            ('block_entries', '=', False),
                        ]
                    else:
                        domain = [
                            ('plan_id', '=', plan.id),
                            ('block_entries', '=', False),
                        ]
                
                node.set("domain", repr(domain))

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        # ── SEARCH: remove inactive segment fields/filters/groupby entirely,
        #            rename active ones to the plan name ────────────────────────
        search_meta = res['views'].get('search')
        if search_meta:
            arch_str = search_meta.get('arch')
            if arch_str:
                try:
                    arch = etree.fromstring(
                        arch_str if isinstance(arch_str, bytes)
                        else arch_str.encode('utf-8')
                    )
                except Exception:
                    arch = None

                if arch is not None:

                    # 1. <field name="segmentN"> nodes in the search bar
                    for node in arch.xpath("//field"):
                        field_name = node.get("name")
                        if not field_name or not field_name.startswith("segment"):
                            continue

                        plan = segment_plan_map.get(field_name)
                        if not plan:
                            node.getparent().remove(node)
                        else:
                            node.set("string", plan.name or field_name.capitalize())

                    # 2. <filter> nodes used for Group By whose context references segmentN
                    #    e.g. context="{'group_by': 'segment2'}"
                    for node in arch.xpath("//filter"):
                        ctx_str = node.get("context", "")
                        if "group_by" not in ctx_str:
                            continue
                        # Extract the group_by value
                        try:
                            ctx = json.loads(ctx_str.replace("'", '"'))
                            group_by_field = ctx.get("group_by", "")
                        except Exception:
                            # fallback: simple string scan
                            group_by_field = ""
                            for part in ctx_str.split("'"):
                                if part.startswith("segment"):
                                    group_by_field = part
                                    break

                        if not group_by_field.startswith("segment"):
                            continue

                        plan = segment_plan_map.get(group_by_field)
                        if not plan:
                            node.getparent().remove(node)
                        else:
                            node.set("string", plan.name or group_by_field.capitalize())

                    search_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res

    def action_load_accounts(self):
        self.ensure_one()

        tier1 = self.tier1_line_id.tier1_id
        fiscal_year = tier1.fiscal_year_id

        if not tier1.budget_ceiling_type_id:
            raise UserError(_("No Ceiling Type set on the parent Tier 1 Ceiling."))

        target_type = tier1.budget_ceiling_type_id.type
        if not target_type:
            raise UserError(_("The selected Ceiling Type has no 'type' value configured."))

        year_type = self.year_type

        planning = self.env['budget.planning'].search(
            [('fiscal_year_id', '=', fiscal_year.id)],
            limit=1
        )
        if not planning:
            raise UserError(_("No Budget Planning found for the selected Fiscal Year."))

        def _has_matching_type(ceiling_type_records):
            return any(ct.type == target_type for ct in ceiling_type_records)

        planning_lines = planning.planning_line_ids.filtered(
            lambda l: l.account_sub_chapter_id
            and l.budget_type_id
            and _has_matching_type(l.account_sub_chapter_id.budget_ceiling_type_ids)
            and _has_matching_type(l.budget_type_id.budget_ceiling_type_ids)
        )

        if not planning_lines:
            raise UserError(_("No planning lines found matching the selected Ceiling Type."))

        amount_field_map = {
            'current': 'amt_current',
            'plus_1': 'amt_plus_1',
            'plus_2': 'amt_plus_2',
        }
        amount_field = amount_field_map.get(year_type)

        account_totals = {}
        for line in planning_lines:
            account = line.account_id
            if not account:
                continue

            amount = getattr(line, amount_field, 0.0) or 0.0
            account_totals.setdefault(account.id, 0.0)
            account_totals[account.id] += amount

        if not account_totals:
            raise UserError(_("No accounts found to load."))

        self.account_detail_ids.unlink()

        vals_list = [
            {
                'detail_id': self.id,
                'account_id': account_id,
                # 'planned_amount': total,
                'segment1': self.segment1.id if self.segment1 else False,
                'segment2': self.segment2.id if self.segment2 else False,
                'segment3': self.segment3.id if self.segment3 else False,
                'segment4': self.segment4.id if self.segment4 else False,
                'segment5': self.segment5.id if self.segment5 else False,
                'segment6': self.segment6.id if self.segment6 else False,
                'segment7': self.segment7.id if self.segment7 else False,
                'segment8': self.segment8.id if self.segment8 else False,
                'segment9': self.segment9.id if self.segment9 else False,
                'segment10': self.segment10.id if self.segment10 else False,
            }
            for account_id, total in account_totals.items()
        ]
        self.env['budget.ceiling.tier1.detail.account'].create(vals_list)

        return True
    
    def action_open_accounts_details(self):
        self.ensure_one()
        # print(f"--------------------------Open accounts details for: {self.ceiling_type}")
        self.write({
            'budget_ceiling_type_id': self.tier1_line_id.budget_ceiling_type_id.id,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Account Details'),
            'res_model': 'budget.ceiling.tier1.detail',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'current',
        }


class BudgetCeilingTier1DetailAccount(models.Model):
    _name = 'budget.ceiling.tier1.detail.account'
    _description = 'Tier 1 Detail Accounts'

    detail_id = fields.Many2one(
        'budget.ceiling.tier1.detail',
        string="Detail",
        required=True,
        ondelete='cascade'
    )

    account_id = fields.Many2one(
        'account.account',
        string="Account",
        required=True,context={'show_parent_account': True}
    )
    
    account_domain=fields.Char(compute="compute_account_domain",store=False)
    segment1 = fields.Many2one('account.analytic.account',string="Segment1")
    segment2 = fields.Many2one('account.analytic.account',string="Segment2")
    segment3 = fields.Many2one('account.analytic.account',string="Segment3")
    segment4 = fields.Many2one('account.analytic.account',string="Segment4")
    segment5 = fields.Many2one('account.analytic.account',string="Segment5")
    segment6 = fields.Many2one('account.analytic.account',string="Segment6")
    segment7 = fields.Many2one('account.analytic.account',string="Segment7")
    segment8 = fields.Many2one('account.analytic.account',string="Segment8")
    segment9 = fields.Many2one('account.analytic.account',string="Segment9")
    segment10 = fields.Many2one('account.analytic.account',string="Segment10")
    planned_amount = fields.Monetary(string="Proposed Amount")
    variance = fields.Monetary(string="Variance")
    ceiling_type = fields.Selection(
        selection=[
            ('tax', 'Tax'),
            ('non_tax', 'Non-Tax'),
            ('centrally_managed', 'Centrally Managed Revenues'),
            ('recurrent_expenditure', 'Recurrent Expenditure'),
            ('capital_expenditure', 'Capital Expenditure'),
            ('centrally_managed_expenses', 'Centrally Managed Expenses'),
        ],
        string="Ceiling Type - Config",
        store=True
    )

    budget_ceiling_type_id = fields.Many2one(related='detail_id.budget_ceiling_type_id', store=True, readonly=True)


    company_id = fields.Many2one(
        related='detail_id.company_id',
        store=True,
        readonly=True
    )

    currency_id = fields.Many2one(
        related='company_id.currency_id',
        readonly=True
    )

    prev_year_commit = fields.Monetary(
        string="Obligations Amount",
        help="Obligations Amount from Allocated Budget lines "
             "for the same account/segments combination, for the fiscal "
             "year preceding this line's target year."
    )
    prev_year_encum = fields.Monetary(
        string="Commitment Amount",
        help="Commitment Amount from Allocated Budget lines "
             "for the same account/segments combination, for the fiscal "
             "year preceding this line's target year."
    )

    label_prev_year_commit = fields.Char(compute='_compute_prev_year_labels', store=False)
    label_prev_year_encum = fields.Char(compute='_compute_prev_year_labels', store=False)

    planned = fields.Monetary(string="Planned")
    actual = fields.Monetary(string="Actual")
    label_planned = fields.Char(compute='_compute_prev_year_labels', store=False)
    label_actual = fields.Char(compute='_compute_prev_year_labels', store=False)


    @api.depends('detail_id.year_type', 'detail_id.fiscal_year_id')
    def _compute_prev_year_labels(self):
        for rec in self:
            fy = rec.detail_id.fiscal_year_id
            base_year = None
            if fy:
                if fy.date_from:
                    base_year = fy.date_from.year
                elif fy.date_to:
                    base_year = fy.date_to.year
            offset = {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(rec.detail_id.year_type, 0)
            prev_year = base_year + offset - 1 if base_year else None
            rec.label_prev_year_commit = f"{prev_year} Obligations Amount" if prev_year else "Prior Year Obligations Amount"
            rec.label_prev_year_encum = f"{prev_year} Commitment Amount" if prev_year else "Prior Year Commitment Amount"
            rec.label_planned = _("%s Planned") % prev_year if prev_year else _("Prior Year Planned")
            rec.label_actual = _("%s Actual") % prev_year if prev_year else _("Prior Year Actual")

    def _get_account_subtree(self, account):
        """The account plus all its descendants (a > b > c > d)."""
        Account = self.env['account.account'].with_context(show_parent_account=True).sudo()
        if ACCOUNT_PARENT_FIELD not in Account._fields:
            raise UserError(_(
                "Account hierarchy field '%s' does not exist on account.account."
            ) % ACCOUNT_PARENT_FIELD)
        subtree = frontier = Account.browse(account.ids)
        while frontier:
            frontier = Account.search([
                (ACCOUNT_PARENT_FIELD, 'in', frontier.ids),
                ('id', 'not in', subtree.ids),
            ])
            subtree |= frontier
        return subtree

    def _get_accounts_for_fetch(self):
        """This row's account plus all its descendants (b + c + d), minus
        any part of the tree that another row of the same ceiling already
        owns, so nothing is counted under two rows."""
        self.ensure_one()
        accounts = self._get_account_subtree(self.account_id)
        for sibling in (self.detail_id.account_detail_ids - self):
            if (sibling.account_id and sibling.account_id != self.account_id
                    and sibling.account_id in accounts):
                accounts -= self._get_account_subtree(sibling.account_id)
        return accounts

    def action_fetch_prev_year_amounts(self):
        BudgetLine = self.env['budget.lines'].with_context(
            show_parent_account=True
        ).sudo()

        for rec in self:
            rec.prev_year_commit = 0.0
            rec.prev_year_encum = 0.0

            if not rec.account_id:
                continue

            prev_fy = rec._get_prev_fiscal_year()
            if not prev_fy:
                continue

            domain = [
                ('budget_id.fiscal_year_id', '=', prev_fy.id),
                ('account_id', 'in', rec._get_accounts_for_fetch().ids),
            ]
            for i in range(1, 11):
                seg = getattr(rec, f'segment{i}', False)
                domain.append((f'segment{i}', '=', seg.id if seg else False))

            lines = BudgetLine.search(domain)
            rec.prev_year_commit = sum(lines.mapped('commit'))
            rec.prev_year_encum = sum(lines.mapped('encum'))

        return True

    def action_fetch_planned_actual(self):
        """Previous-year planned (prior approved tier1 account lines) and
        actual (revenue.receipt) for this account + segments combination."""
        Receipt = self.env.get('revenue.receipt')
        Account = self.env['budget.ceiling.tier1.detail.account']
        for rec in self:
            rec.planned = 0.0
            rec.actual = 0.0
            if not rec.account_id:
                continue
            prev_fy = rec._get_prev_fiscal_year()
            if not prev_fy:
                continue
            detail = rec.detail_id
            seg_domain = [
                (f'segment{i}', '=', rec[f'segment{i}'].id if rec[f'segment{i}'] else False)
                for i in range(1, 11)
            ]
            prev_accounts = Account.search(seg_domain + [
                ('account_id', '=', rec.account_id.id),
                ('detail_id.fiscal_year_id', '=', prev_fy.id),
                ('detail_id.budget_ceiling_type_id', '=', detail.budget_ceiling_type_id.id),
                ('detail_id.year_type', '=', detail.year_type),
                ('detail_id.detail_type', '=', detail.detail_type),
                ('detail_id.tier1_line_id.tier1_id.state', '=', 'approved'),
                ('detail_id.tier1_line_id.tier1_id.active', '=', True),
            ])
            rec.planned = sum(prev_accounts.mapped('planned_amount'))
            if Receipt is not None and prev_fy.date_from and prev_fy.date_to:
                receipts = Receipt.search(seg_domain + [
                    ('date', '>=', prev_fy.date_from),
                    ('date', '<=', prev_fy.date_to),
                    ('state', '=', 'approved'),
                    ('source_type', '=', 'tax_system'),
                ])
                rec.actual = sum(receipts.mapped('amount'))
        return True

    def _get_prev_fiscal_year(self):
        """Return the account.fiscal.year recordset (0 or 1 rec) that
        represents the calendar year before this line's own target year,
        taking the parent detail's year_type (current/plus_1/plus_2) into
        account — not just the ceiling's base fiscal year."""
        self.ensure_one()
        detail = self.detail_id
        tier1 = detail.tier1_line_id.tier1_id
        fy = tier1.fiscal_year_id
        if not fy:
            return self.env['account.fiscal.year']

        base_year = fy.date_from.year if fy.date_from else (
            fy.date_to.year if fy.date_to else False
        )
        if not base_year:
            return self.env['account.fiscal.year']

        offset = {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(detail.year_type, 0)
        target_year = base_year + offset
        prev_year = target_year - 1

        candidate_fys = self.env['account.fiscal.year'].search([
            ('company_id', '=', fy.company_id.id),
        ])
        return candidate_fys.filtered(
            lambda f: (f.date_from and f.date_from.year == prev_year)
            or (not f.date_from and f.date_to and f.date_to.year == prev_year)
        )[:1]
    
    
    @api.depends('detail_id.tier1_line_id.budget_ceiling_type_id')
    def compute_account_domain(self):
        for rec in self:
            domain = []
    
            ceiling_type = rec.detail_id.tier1_line_id.budget_ceiling_type_id  
            if ceiling_type:
                accounts = self.env['account.account'].with_context(show_parent_account=True).sudo().search([
                    (
                        'account_chapter_id.budget_ceiling_type_ids',
                        'in',
                        ceiling_type.id
                    )
                ])
    
                domain = [('id', 'in', accounts.ids)]
    
            rec.account_domain = json.dumps(domain)
        


    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list) 
        ceiling_type = self.env.context.get('ceiling_type')  
        if ceiling_type:
            res['ceiling_type'] = ceiling_type    
        return res

    _sql_constraints = [
        (
            'unique_account_per_detail',
            'unique(detail_id, account_id)',
            'Each account can appear only once per organization.'
        )
    ]


    