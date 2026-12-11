from collections import defaultdict
from odoo import api, fields, models, _
import json
from odoo.exceptions import ValidationError,UserError
from lxml import etree
from datetime import datetime
from dateutil.relativedelta import relativedelta


class BudgetPreparation(models.Model):
    _name = "budget.preparation"
    _description = "Budget Preparation"
    _inherit = ["mail.thread","auth.document.mixin","statusbar.time.mixin"]

    active = fields.Boolean(string="Active", default=True)



    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('approved', 'Approved'),        
        ], 'Status', default='draft')
    name = fields.Char(string="Preparation Name")
    fiscal_year_id = fields.Many2one('account.fiscal.year', string="Budget Year", required=True)
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1" ,required=True)
    preparation_l1_ids = fields.One2many('budget.preparation.l1', 'preparation_id', string='Preparation Lines')
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
        required=True
    )
    sub_chapter_id = fields.Many2one('account.chapter', string="Account Group",domain="[('budget_ceiling_type_ids', 'in', budget_ceiling_type_id)]")
    sub_chapter_ids = fields.Many2many('account.chapter', string="Account Groups",domain="[('budget_ceiling_type_ids', 'in', budget_ceiling_type_id)]")
    button_label = fields.Char(compute="_compute_button_label")
    additional_details_ids = fields.One2many(
    'additional.details',
    'budget_preparation_id',
    domain=[('year_type', '=', 'current')],
    string="Additional Details"
    )
    has_selected_additional_details = fields.Boolean(
        compute="_compute_has_selected_additional_details"
    )
    amount_labels_json = fields.Char(compute='_compute_amount_labels_json')

                        

    _AMOUNT_COLS = [["current_year_approved", "plus_1_approved", "plus_2_approved"],
                    ["current_year_approved_final", "plus_1_approved_final", "plus_2_approved_final"]]

    additional_details_row_col_count = fields.Integer(
        compute='_compute_additional_details_row_col_count'
    )


    @api.constrains('fiscal_year_id', 'budget_ceiling_type_id')
    def _check_budget_circular_approved(self):
        for rec in self:
            if not rec.fiscal_year_id or not rec.budget_ceiling_type_id:
                continue
            ctype = 'capital' if rec.budget_ceiling_type_id.type == 'capital_expenditure' else 'recurrent'
            self.env['budget.circular']._check_circular_approved(rec.fiscal_year_id, ctype)
    
    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_circular_check(self):
        try:
            self._check_budget_circular_approved()
        except ValidationError as e:
            return {'warning': {'title': _("Budget Circular"), 'message': e.args[0]}}


    @api.constrains('segment1')
    def _check_segment_used_in_l2(self):
        L2 = self.env['budget.preparation.l2']
    
        for rec in self:
            if not rec.segment1:
                continue
    
            l2_exists = L2.search([
                ('segment1', '=', rec.segment1.id),
                ('budget_preparation_l1_id.preparation_id.fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('budget_preparation_l1_id.preparation_id.budget_ceiling_type_id', '=', rec.budget_ceiling_type_id.id),
            ], limit=1)
    
            if l2_exists:
                raise ValidationError(_(
                    "Segment is already used in Budget Preparation (%s) L2 for the same Budget Year and Budget Ceiling Type."
                )% l2_exists.budget_preparation_l1_id.preparation_id.name)

    @api.depends('fiscal_year_id')
    def _compute_additional_details_row_col_count(self):
        allowed = self.env.company.allowed_analytic_plan_ids
        visible = 0
        for i in range(1, 11):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', f'segment{i}')], limit=1)
            if plan and plan in allowed:
                visible += 1
        for rec in self:
            rec.additional_details_row_col_count = 1 + visible + 1
    
    
    @api.depends('fiscal_year_id')
    def _compute_amount_labels_json(self):
        for rec in self:
            rec.amount_labels_json = json.dumps([
                {"label": "Requested Amount", "columns": self._AMOUNT_COLS[0]},
                {"label": "Approved Amount", "columns": self._AMOUNT_COLS[1]},
            ])
    
    @api.depends('additional_details_ids.is_selected')
    def _compute_has_selected_additional_details(self):
        for rec in self:
            rec.has_selected_additional_details = any(
                rec.additional_details_ids.mapped('is_selected')
            )

    def action_copy_requested_to_approved(self):
        for rec in self:
            selected_lines = rec.additional_details_ids.filtered(
                lambda l: l.is_selected
            )
            for line in selected_lines:
                line.write({
                    'current_year_approved_final': line.current_year_approved,
                    'plus_1_approved_final': line.plus_1_approved,
                    'plus_2_approved_final': line.plus_2_approved,
                    'is_selected': False,  # uncheck after copying
                })

    def _compute_button_label(self):
        for rec in self:
            if rec.fiscal_year_id:
                prev_year = int(rec.fiscal_year_id.name) - 1
                rec.button_label = f"{prev_year} Preparation"
            else:
                rec.button_label = "Preparation"
                
    def action_open_budget(self):
        self.ensure_one()
    
        domain = [('id', '!=', self.id)]
    
        if self.budget_ceiling_type_id:
            domain.append(('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id))
    
        if self.segment1:
            domain.append(('segment1', '=', self.segment1.id))
    
        return {
            'type': 'ir.actions.act_window',
            'name': 'Preparation',
            'res_model': 'budget.preparation',
            'view_mode': 'list,form',
            'domain': domain,
            'context': {
                'default_budget_ceiling_type_id': self.budget_ceiling_type_id.id if self.budget_ceiling_type_id else False,
                'default_segment1': self.segment1.id if self.segment1 else False,
            },
        }
        
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '') == '':
                vals['name'] = self.env['ir.sequence'].next_by_code('tbip.budget.preparation') or 'New'
        return super().create(vals_list)
    
    @api.constrains('fiscal_year_id', 'segment1', 'budget_ceiling_type_id')
    def _check_unique_fy_segment(self):
        for rec in self:
            if not rec.fiscal_year_id or not rec.segment1 or not rec.budget_ceiling_type_id:
                continue
    
            existing = self.search([
                ('id', '!=', rec.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('segment1', '=', rec.segment1.id),
                ('budget_ceiling_type_id', '=', rec.budget_ceiling_type_id.id),
            ], limit=1)
    
            if existing:
                raise ValidationError(
                    _("Budget Preparation already exists for this Fiscal Year, Segment, and Ceiling Type.")
                )


    def _aggregate_line(self, aggregation, line):
        def _update(orgs, field):
            for org in orgs:
                if org.segment1.id != self.segment1.id:
                    continue

                key = line.account_id.id

                if key not in aggregation:
                    aggregation[key] = {
                        'account_id': line.account_id.id,
                        'proposed_ceiling_amount': 0.0,
                        'proposed_ceiling_amount_fy1': 0.0,
                        'proposed_ceiling_amount_fy2': 0.0,
                    }

                aggregation[key][field] += org.proposed_amount or 0.0

        _update(line.organization_detail_ids, 'proposed_ceiling_amount')
        _update(line.organization_fy1_ids, 'proposed_ceiling_amount_fy1')
        _update(line.organization_fy2_ids, 'proposed_ceiling_amount_fy2')

    def _aggregate_tier1_active_line(self, aggregation, line):
        layer = self.segment1.tier_type_id.layer  # general / central / local

        field_map = {
            'general': [
                'detail_general_ids',
                'detail_general_fy1_ids',
                'detail_general_fy2_ids',
            ],
            'central': [
                'detail_central_ids',
                'detail_central_fy1_ids',
                'detail_central_fy2_ids',
            ],
            'local': [
                'detail_local_ids',
                'detail_local_fy1_ids',
                'detail_local_fy2_ids',
            ],
        }

        agg_field_map = {
            'current': 'proposed_ceiling_amount',
            'plus_1': 'proposed_ceiling_amount_fy1',
            'plus_2': 'proposed_ceiling_amount_fy2',
        }

        fields = field_map.get(layer)
        if not fields:
            return

        for field_name in fields:
            details = line[field_name]

            for det in details:

                year = det.year_type
                agg_field = agg_field_map.get(year)
                if not agg_field:
                    continue

                if det.segment1.id != self.segment1.id:
                    continue

                if self.budget_ceiling_type_id and \
                det.budget_ceiling_type_id != self.budget_ceiling_type_id:
                    continue

                for acc in det.account_detail_ids:
                    if acc.segment1 and acc.segment1.id != self.segment1.id:
                        continue

                    account = acc.account_id.with_context(show_parent_account=True)
                    key = account.id

                    if key not in aggregation:
                        aggregation[key] = {
                            'account_id': account.id,
                            'proposed_ceiling_amount': 0.0,
                            'proposed_ceiling_amount_fy1': 0.0,
                            'proposed_ceiling_amount_fy2': 0.0,
                        }

                    aggregation[key][agg_field] += acc.planned_amount or 0.0

    def action_fetch_from_ceiling_t2(self):
        self.ensure_one()

        if not self.fiscal_year_id or not self.segment1:
            raise UserError(_("Please select Fiscal Year and Segment1."))

        aggregation = {}
        tier_level = self.segment1.tier_type_id.tier

        if tier_level == '1':
            tier_records = self.env['budget.ceiling.tier1'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('budget_ceiling_type_id', '=', self.budget_ceiling_type_id.id),
                ('state', '=', 'approved'),
            ])


        elif tier_level == '2':

            all_tier2 = self.env['budget.ceiling.tier2'].search([
                ('fiscal_year_id', '=', self.fiscal_year_id.id),
                ('state', '=', 'approved'),
            ])

            tier_records = all_tier2.filtered(
                            lambda t: any(
                                org.segment1.id == self.segment1.id
                                for line in t.line_ids
                                for org in (
                                    line.organization_detail_ids |
                                    line.organization_fy1_ids |
                                    line.organization_fy2_ids
                                )
                            )
                        )
        else:
            tier_records = []

        if not tier_records:
            raise UserError(_("No records found for selected conditions."))

        if tier_level == '2':
            for tier in tier_records:
            
                for line in tier.line_ids:

                    account = line.account_id.with_context(show_parent_account=True)
                    chapter = account.account_chapter_id

                    if self.sub_chapter_ids and chapter not in self.sub_chapter_ids:
                        continue

                    if self.budget_ceiling_type_id and \
                    self.budget_ceiling_type_id not in chapter.budget_ceiling_type_ids:
                        continue

                    self._aggregate_line(aggregation, line)
        elif tier_level == '1':
                for tier in tier_records:
                    for line in tier.line_ids:

                        if self.budget_ceiling_type_id and \
                        line.budget_ceiling_type_id != self.budget_ceiling_type_id:
                            continue

                        self._aggregate_tier1_active_line(aggregation, line)



        if not aggregation:
            raise UserError(_("No matching data found after applying filters."))

        self.preparation_l1_ids.unlink()

        vals_list = []
        for vals in aggregation.values():
            vals.update({
                'preparation_id': self.id,
                'segment1': self.segment1.id,
            })
            vals_list.append(vals)

        self.env['budget.preparation.l1'].create(vals_list)

        return True
        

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

            # ── segment1 on the main form ──
            for node in arch.xpath("//field"):
                field_name = node.get("name")

                if field_name != "segment1":
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', 'segment1')], limit=1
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

                node.set("string", plan.name or "Segment 1")

                allowed_values = getattr(
                    user, 'allowed_segment1_ids', self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids

                domain = [
                    ('plan_id', '=', plan.id),
                    ('block_entries', '=', False),
                ]
                if allowed_ids:
                    domain.insert(1, ('id', 'child_of', allowed_ids))

                node.set("domain", json.dumps(domain))

            # ── all segments inside additional_details_ids ──
            for node in arch.xpath(
                "//field[ancestor::field[@name='additional_details_ids']]"
            ):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if plan:
                    node.set("string", plan.name or field_name.replace('_', ' ').title())

                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account']
                )
                allowed_ids = allowed_values.ids

                restrict = f"('id','child_of',{allowed_ids})," if allowed_ids else ""
                node.set(
                    "domain",
                    f"[{restrict}('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]"
                )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    

    def write(self, vals):
        if vals.get('state') in ('pending_approval', 'approved'):
            self._check_variance_explained()
        return super().write(vals)

    def _check_variance_explained(self):
        for rec in self:
            missing = rec.preparation_l1_ids.filtered(
                lambda l: l.has_variance
                and (
                    (l.balance or 0.0) > 0.0
                    or (l.balance_fy1 or 0.0) > 0.0
                    or (l.balance_fy2 or 0.0) > 0.0
                )
                and not (l.variance_note or '').strip()
            )
            if missing:
                names = [
                    l.account_id.with_context(show_parent_account=True).display_name
                    for l in missing
                ]
                raise ValidationError(_(
                    "Variance is greater than zero. An Explanatory Note must be added before approval.\n"
                    "Lines missing a note:\n%s",
                    "\n".join(names),
                ))


class BudgetPreparationL1(models.Model):
    _name = "budget.preparation.l1"
    _description = "Budget Preparation L1"
    _inherit = "mail.thread"
    _rec_name = 'preparation_id'


    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', store=True, readonly=True,default=lambda self: self.env.company)

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_id = fields.Many2one(
        "account.account", 
        string="Account",domain="[('company_ids', 'in', [company_id])]",
        context={'show_parent_account': True}
    )
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    preparation_id = fields.Many2one('budget.preparation', string="Budget Preparation")
    fy_planned_amount = fields.Monetary(string="FY Planned Amount")
    fy_requested_amount = fields.Monetary(string="FY Requested Amount",compute="_compute_requested_amount",store=True)
    plus_1_projected_amount = fields.Monetary(string="FY+1 Projected Amount")
    plus_1_requested_amount = fields.Monetary(string="FY+1 Requested Amount")
    plus_2_projected_amount = fields.Monetary(string="FY+2 Projected Amount")
    plus_2_requested_amount = fields.Monetary(string="FY+2 Requested Amount")

    label_fy_planned_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_fy_requested_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_1_projected_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_1_requested_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_2_projected_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_2_requested_amount = fields.Char(compute='_compute_fy_labels', store=False)
    budget_preparation_l2_ids=fields.One2many('budget.preparation.l2','budget_preparation_l1_id','L2')
    budget_preparation_l2_current_ids=fields.One2many('budget.preparation.l2','budget_preparation_l1_id','L2 FY',domain=[('year_type', '=', 'current')])
    budget_preparation_l2_fy1_ids=fields.One2many('budget.preparation.l2','budget_preparation_l1_id','L2 FY+1',domain=[('year_type', '=', 'plus_1')])
    budget_preparation_l2_fy2_ids=fields.One2many('budget.preparation.l2','budget_preparation_l1_id','L2 FY+2',domain=[('year_type', '=', 'plus_2')])
    remaining_amount=fields.Monetary(string="Remaining Amount",compute="_compute_remaining_amount",store=True)
    
    
    proposed_ceiling_amount=fields.Monetary(string="Proposed Ceiling")
    proposed_ceiling_amount_fy1=fields.Monetary(string="Proposed Ceiling FY+1")
    proposed_ceiling_amount_fy2=fields.Monetary(string="Proposed Ceiling FY+2")
    label_proposed_ceiling_amount = fields.Char(compute='_compute_fy_labels', store=False)
    label_proposed_ceiling_amount_fy1 = fields.Char(compute='_compute_fy_labels', store=False)
    label_proposed_ceiling_amount_fy2 = fields.Char(compute='_compute_fy_labels', store=False)
    year_type = fields.Selection([
        ('current', 'Current'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
    ], string="Year Type")
    
    balance = fields.Monetary(
        string="Variance",
        compute="_compute_balance",
        store=True
    )
    
    balance_fy1 = fields.Monetary(
        string="Variance FY+1",
        compute="_compute_balance",
        store=True
    )
    
    balance_fy2 = fields.Monetary(
        string="Variance FY+2",
        compute="_compute_balance",
        store=True
    )
    
    label_balance = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    label_balance_fy1 = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    label_balance_fy2 = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    off_budget_amount = fields.Monetary(
        string="Off Budget Funding",
        compute="_compute_balance",
        store=True
    )
    
    off_budget_amount_fy1 = fields.Monetary(
        string="Off Budget Funding FY+1",
        compute="_compute_balance",
        store=True
    )
    
    off_budget_amount_fy2 = fields.Monetary(
        string="Off Budget Funding FY+2",
        compute="_compute_balance",
        store=True
    )
    
    label_off_budget_amount = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    label_off_budget_amount_fy1 = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    label_off_budget_amount_fy2 = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    total_deviation_amount = fields.Float(
    string="Total Deviation Amount ",
    compute="_compute_total_deviation_amount",
    store=True
    )
    
    total_deviation_amount_f1 = fields.Float(
        string="Total Deviation Amount FY+1",
        compute="_compute_total_deviation_amount",
        store=True
    )
    
    total_deviation_amount_f2 = fields.Float(
        string="Total Deviation Amount FY+2",
        compute="_compute_total_deviation_amount",
        store=True
    )
    
    # Dynamic Labels
    label_total_deviation_amount = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    label_total_deviation_amount_f1 = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    
    label_total_deviation_amount_f2 = fields.Char(
        compute="_compute_total_deviation_labels"
    )
    budget_ceiling_type_name = fields.Char(
    related='preparation_id.budget_ceiling_type_id.name',
    store=False
    )

    total_current_year_approved = fields.Monetary(
        string="Actual Prepared Amount",
        compute="_compute_total_current_year_approved",
        store=True,
    )

    @api.depends('budget_preparation_l2_current_ids.current_year_approved')
    def _compute_total_current_year_approved(self):
        for rec in self:
            rec.total_current_year_approved = sum(
                rec.budget_preparation_l2_current_ids.mapped('current_year_approved')
            )
    additional_details_ids = fields.One2many(
    'additional.details',
    'budget_preparation_l1_id',
    domain=[('year_type', '=', 'current')],
    string="Additional Details"
    )
    
    ceiling_type_code = fields.Selection(
        related='preparation_id.budget_ceiling_type_id.type',
        string='Ceiling Type Code',
        store=False,
    )

    # True when this L1's account (or its sub-group) is flagged Salary & Allowances.
    # Drives visibility of the "Payroll Data" button. Computed (not related)
    # because is_salary_allowance is defined in another module.
    is_salary_account = fields.Boolean(
        string='Is Salary Account',
        compute='_compute_is_salary_account',
        store=False,
    )
    preparation_state = fields.Selection(
        related='preparation_id.state',
        string="Preparation Status",
        store=True,
        readonly=True,
    )

    @api.depends('account_id', 'account_sub_chapter_id')
    def _compute_is_salary_account(self):
        for rec in self:
            acc = rec.account_id.with_context(show_parent_account=True) if rec.account_id else rec.account_id
            sub = rec.account_sub_chapter_id or (acc.account_chapter_id if acc else False)
            rec.is_salary_account = bool(
                getattr(sub, 'is_salary_allowance', False)
            )

    variance_note = fields.Text(string="Explanatory Note")
    has_variance = fields.Boolean(compute='_compute_has_variance')

    @api.depends('balance', 'balance_fy1', 'balance_fy2', 'ceiling_type_id.type')
    def _compute_has_variance(self):
        for rec in self:
            rec.has_variance = (
                rec.ceiling_type_id.type == 'capital_expenditure'
                and any(
                    not rec.currency_id.is_zero(v)
                    for v in (rec.balance, rec.balance_fy1, rec.balance_fy2)
                )
            )
    history_groups_json = fields.Char(compute='_compute_history_groups_json')

                        

    _HISTORY_COLS = ["y_minus_2_approved", "y_minus_2_actual", "y_minus_1_approved"]
    
    historical_data_row_col_count = fields.Integer(
        compute='_compute_historical_data_row_col_count'
    )

    sector_ids = fields.One2many(
        'budget.preparation.l1.sector.line',
        'preparation_l1_id',
        string="Sectors"
    )

    ceiling_type_id = fields.Many2one(
    related='preparation_id.budget_ceiling_type_id',
    store=True,
    )

    EXPENDITURE_TYPES = (
        'recurrent_expenditure', 'capital_expenditure',
        'centrally_managed_expenses', 'technical_expenditure',
    )

    @api.depends('preparation_id.budget_ceiling_type_id')
    def _compute_historical_data_row_col_count(self):
        allowed = self.env.company.allowed_analytic_plan_ids
        Plan = self.env['account.analytic.plan']
        visible_segments = 0
        for i in range(1, 11):
            plan = Plan.search([('segments', '=', f'segment{i}')], limit=1)
            if plan and plan in allowed:
                visible_segments += 1

        for rec in self:
            extra = 3 if rec.ceiling_type_code in self.EXPENDITURE_TYPES else 0
            # visible segments + account_id + (commitment + obligation + procurement)
            rec.historical_data_row_col_count = visible_segments + 1 + extra
    
   
    @api.depends('preparation_id')
    def _compute_history_groups_json(self):
        
        for rec in self:
            rec.history_groups_json = json.dumps([
                {"label": "Historical Data", "columns": self._HISTORY_COLS}
            ])
            
    @api.depends('preparation_id.fiscal_year_id')
    def _compute_total_deviation_labels(self):
        for rec in self:
            fy = rec.preparation_id.fiscal_year_id
            year = None
    
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year
    
            if year:
                rec.label_total_deviation_amount = (
                    f"{year}"
                )
    
                rec.label_total_deviation_amount_f1 = (
                    f"{year + 1}"
                )
    
                rec.label_total_deviation_amount_f2 = (
                    f"{year + 2}"
                )
                
                rec.label_balance = (
                    f"{year}"
                )
    
                rec.label_balance_fy1 = (
                    f"{year + 1}"
                )
    
                rec.label_balance_fy2 = (
                    f"{year + 2}"
                )
                
                rec.label_off_budget_amount = (
                    f"{year}"
                )
    
                rec.label_off_budget_amount_fy1 = (
                    f"{year + 1}"
                )
    
                rec.label_off_budget_amount_fy2 = (
                    f"{year + 2}"
                )
    
            else:
                rec.label_total_deviation_amount = "FY"
                rec.label_total_deviation_amount_f1 = "FY+1"
                rec.label_total_deviation_amount_f2 = "FY+2"
                rec.label_balance = "FY"
                rec.label_balance_fy1 = "FY+1"
                rec.label_balance_fy2 = "FY+2"
                rec.label_off_budget_amount = "FY"
                rec.label_off_budget_amount_fy1 = "FY+1"
                rec.label_off_budget_amount_fy2 = "FY+2"

    @api.depends(
    'preparation_id.fiscal_year_id',
    'year_type',
    'proposed_ceiling_amount',
    'proposed_ceiling_amount_fy1',
    'proposed_ceiling_amount_fy2'
    )
    def _compute_total_deviation_amount(self):
        for rec in self:
            rec.total_deviation_amount = 0.0
            rec.total_deviation_amount_f1 = 0.0
            rec.total_deviation_amount_f2 = 0.0
            
            if not rec.preparation_id.fiscal_year_id:
                continue
    
            ceiling = self.env['budget.strategic.ceiling'].search([
                ('fiscal_year_id', '=', rec.preparation_id.fiscal_year_id.id)
            ], limit=1)
            
            deviation_limit_1 = ceiling.approved_deviation_limit_fy or 0.0
        
            deviation_limit_2 = ceiling.approved_deviation_limit_fy1 or 0.0
        
            deviation_limit_3= ceiling.approved_deviation_limit_fy2 or 0.0
                
            
    
            # Compute all three directly
            rec.total_deviation_amount = (rec.proposed_ceiling_amount or 0.0) * (1 + deviation_limit_1 / 100)
            rec.total_deviation_amount_f1 = (rec.proposed_ceiling_amount_fy1 or 0.0) * (1 + deviation_limit_2 / 100)
            rec.total_deviation_amount_f2 = (rec.proposed_ceiling_amount_fy2 or 0.0) * (1 + deviation_limit_3 / 100)
            

    # def action_fetch_procurement_amount(self):
    #     self.ensure_one()

    #     preparation = self.preparation_id
    #     segment_fields = [f'segment{i}' for i in range(1, 11)]
    #     year_type = self.year_type or 'current'

    #     lines = self.budget_preparation_l2_ids.filtered(
    #         lambda l: l.year_type == year_type
    #     ).with_context(show_parent_account=True).sudo()
    #     if not lines:
    #         raise UserError(_("There are no lines to fetch amounts for. "
    #                         "Fetch or add lines first."))

    #     Account = self.env['account.account'].with_context(show_parent_account=True).sudo()

    #     # ---------- Procurement ----------
    #     capital = preparation.budget_ceiling_type_id.type == 'capital_expenditure'
    #     org_ids = set(lines.mapped('segment1').ids)
    #     if preparation.segment1:
    #         org_ids.add(preparation.segment1.id)
    #     plans = self.env['procurement.plan'].sudo().search([
    #         ('fiscal_year', '=', preparation.fiscal_year_id.id),
    #         ('segment1', 'in', list(org_ids)),
    #         ('state', '=', 'approved'),
    #     ])
    #     plan_lines = plans.mapped('line_ids').filtered(
    #         lambda p: bool(p.project_ref_id) == capital
    #     )
    #     by_segments = defaultdict(list)
    #     for pl in plan_lines:
    #         by_segments[tuple(pl[f].id for f in segment_fields)].append(pl)
    #     accounts_under = {}

    #     # ---------- Commitment / Obligations ----------
    #     budget_lines = self.env['budget.lines'].with_context(
    #         show_parent_account=True
    #     ).sudo().search([
    #         ('budget_id.fiscal_year_id', '=', preparation.fiscal_year_id.id),
    #         ('budget_id.state', '=', 'approved'),
    #         ('account_id', 'in', lines.mapped('account_id').ids),
    #     ])
    #     by_key = defaultdict(lambda: self.env['budget.lines'].sudo())
    #     for bl in budget_lines:
    #         by_key[(bl.account_id.id, tuple(bl[f].id for f in segment_fields))] |= bl

    #     matched_proc = matched_bl = 0
    #     for line in lines:
    #         seg_key = tuple(line[f].id for f in segment_fields)

    #         proc = 0.0
    #         if line.account_id:
    #             if line.account_id.id not in accounts_under:
    #                 accounts_under[line.account_id.id] = set(
    #                     Account.search([('id', 'child_of', line.account_id.id)]).ids)
    #             allowed = accounts_under[line.account_id.id]
    #             proc = sum(pl.estimated_amounts or 0.0
    #                     for pl in by_segments.get(seg_key, [])
    #                     if pl.budget_code_id.id in allowed)

    #         bls = by_key.get((line.account_id.id, seg_key))
    #         obligation = sum(bls.mapped('commit')) if bls else 0.0
    #         commitment = sum(bls.mapped('encum')) if bls else 0.0

    #         matched_proc += bool(proc)
    #         matched_bl += bool(obligation or commitment)
    #         line.write({
    #             'procurement_amount': proc,
    #             'obligation_amount': obligation,
    #             'commitment_amount': commitment,
    #         })

    #     return {
    #         'type': 'ir.actions.client',
    #         'tag': 'display_notification',
    #         'params': {
    #             'title': _("Amounts updated"),
    #             'message': _("%(t)s line(s): %(p)s matched procurement, %(b)s matched a budget line.",
    #                         t=len(lines), p=matched_proc, b=matched_bl),
    #             'type': 'success',
    #             'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
    #         },
    #     }
    def action_fetch_procurement_amount(self):
        self.ensure_one()

        preparation = self.preparation_id
        segment_fields = [f'segment{i}' for i in range(1, 11)]
        year_type = self.year_type or 'current'

        lines = self.budget_preparation_l2_ids.filtered(
            lambda l: l.year_type == year_type
        ).with_context(show_parent_account=True).sudo()
        if not lines:
            raise UserError(_("There are no lines to fetch amounts for. "
                            "Fetch or add lines first."))

        Account = self.env['account.account'].with_context(show_parent_account=True).sudo()
        FiscalYear = self.env['account.fiscal.year'].sudo()

        # -------- Resolve current + previous fiscal years --------
        fy_current = preparation.fiscal_year_id
        fy_prev = False
        if fy_current and fy_current.date_from:
            prev_start = fy_current.date_from.replace(year=fy_current.date_from.year - 1,
                                                    month=1, day=1)
            prev_end = prev_start.replace(month=12, day=31)
            fy_prev = FiscalYear.search([
                ('date_from', '>=', prev_start),
                ('date_to', '<=', prev_end),
            ], limit=1)

        # ---------- Procurement (current year, before_budget_approval) ----------
        capital = preparation.budget_ceiling_type_id.type == 'capital_expenditure'
        org_ids = set(lines.mapped('segment1').ids)
        if preparation.segment1:
            org_ids.add(preparation.segment1.id)

        plans_current = self.env['procurement.plan'].sudo().search([
            ('fiscal_year', '=', fy_current.id),
            ('segment1', 'in', list(org_ids)),
            ('state', '=', 'approved'),
        ])
        plan_lines_current = plans_current.mapped('line_ids').filtered(
            lambda p: bool(p.project_ref_id) == capital
        )
        by_segments_current = defaultdict(list)
        for pl in plan_lines_current:
            by_segments_current[tuple(pl[f].id for f in segment_fields)].append(pl)

        # ---------- Procurement (previous year, after_budget_approval) ----------
        plans_prev = self.env['procurement.plan'].sudo().browse()
        if fy_prev:
            plans_prev = self.env['procurement.plan'].sudo().search([
                ('fiscal_year', '=', fy_prev.id),
                ('segment1', 'in', list(org_ids)),
                ('state', '=', 'approved'),
            ])
        plan_lines_prev = plans_prev.mapped('line_ids').filtered(
            lambda p: bool(p.project_ref_id) == capital
        )
        by_segments_prev = defaultdict(list)
        for pl in plan_lines_prev:
            by_segments_prev[tuple(pl[f].id for f in segment_fields)].append(pl)

        accounts_under = {}
       
        # ---------- Commitment / Obligations (current year) ----------
        budget_lines_current = self.env['budget.lines'].with_context(
            show_parent_account=True
        ).sudo().search([
            ('budget_id.fiscal_year_id', '=', fy_current.id),
            ('budget_id.state', '=', 'approved'),
            ('account_id', 'in', lines.mapped('account_id').ids),
        ])
        
        by_key_current = defaultdict(lambda: self.env['budget.lines'].sudo())
        for bl in budget_lines_current:
            by_key_current[(bl.account_id.id, tuple(bl[f].id for f in segment_fields))] |= bl

        # ---------- Commitment / Obligations (previous year) ----------
        by_key_prev = defaultdict(lambda: self.env['budget.lines'].sudo())
        if fy_prev:
            budget_lines_prev = self.env['budget.lines'].with_context(
                show_parent_account=True
            ).sudo().search([
                ('budget_id.fiscal_year_id', '=', fy_prev.id),
                ('budget_id.state', '=', 'approved'),
                ('account_id', 'in', lines.mapped('account_id').ids),
            ])
            for bl in budget_lines_prev:
                by_key_prev[(bl.account_id.id, tuple(bl[f].id for f in segment_fields))] |= bl

        matched_proc = matched_bl = 0
        for line in lines:
            seg_key = tuple(line[f].id for f in segment_fields)

            # Resolve child accounts once per account
            if line.account_id and line.account_id.id not in accounts_under:
                accounts_under[line.account_id.id] = set(
                    Account.search([('id', 'child_of', line.account_id.id)]).ids)
            allowed = accounts_under.get(line.account_id.id, set())

            # Current year procurement
            proc = 0.0
            if line.account_id:
                proc = sum(pl.estimated_amounts or 0.0
                        for pl in by_segments_current.get(seg_key, [])
                        if pl.budget_code_id.id in allowed)

            # Previous year procurement
            prev_proc = 0.0
            if line.account_id:
                prev_proc = sum(pl.estimated_amounts or 0.0
                                for pl in by_segments_prev.get(seg_key, [])
                                if pl.budget_code_id.id in allowed)

            # Current year commit/obligation
            bls = by_key_current.get((line.account_id.id, seg_key))
            obligation = sum(bls.mapped('commit')) if bls else 0.0
            commitment = sum(bls.mapped('encum')) if bls else 0.0

            # Previous year commit/obligation
            bls_prev = by_key_prev.get((line.account_id.id, seg_key))
            prev_obligation = sum(bls_prev.mapped('commit')) if bls_prev else 0.0
            prev_commitment = sum(bls_prev.mapped('encum')) if bls_prev else 0.0

            matched_proc += bool(proc or prev_proc)
            matched_bl += bool(obligation or commitment or prev_obligation or prev_commitment)

            line.write({
                'procurement_amount': proc,
                'prev_procurement_amount': prev_proc,
                'commitment_amount': commitment,
                'obligation_amount': obligation,
                'prev_commitment_amount': prev_commitment,
                'prev_obligation_amount': prev_obligation,
            })
            

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Amounts updated"),
                'message': _("%(t)s line(s): %(p)s matched procurement, %(b)s matched a budget line.",
                            t=len(lines), p=matched_proc, b=matched_bl),
                'type': 'success',
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
    
    
    def action_fetch_procurement_line(self):
        preparation = self.preparation_id

        procurement_plan = self.env['procurement.plan'].search([
            ('fiscal_year', '=', preparation.fiscal_year_id.id),
            ('segment1', '=', preparation.segment1.id),
            ('state', '=', 'approved'),
        ])

        if not procurement_plan:
            raise ValidationError(
                _("No Procurement Plan found for the selected Fiscal Year and Segment.")
            )

        # Get current account and all its children
        account_ids = self.env['account.account'].search([
            ('id', 'child_of', self.account_id.id)
        ]).ids

        vals_list = []

        for procurement_line in procurement_plan.line_ids:

            # Capital Expenditure -> only project-related lines
            if self.preparation_id.budget_ceiling_type_id.type == 'capital_expenditure':
                
                if not procurement_line.project_ref_id:
                    continue
            # Other budget types -> only non-project-related lines
            else:
                if procurement_line.project_ref_id:
                    continue

            if procurement_line.budget_code_id.id not in account_ids:
                continue

            vals_list.append({
                'budget_preparation_l1_id': self.id,
                'segment1': procurement_line.segment1.id,
                'segment2': procurement_line.segment2.id,
                'segment3': procurement_line.segment3.id,
                'segment4': procurement_line.segment4.id,
                'segment5': procurement_line.segment5.id,
                'segment6': procurement_line.segment6.id,
                'segment7': procurement_line.segment7.id,
                'segment8': procurement_line.segment8.id,
                'segment9': procurement_line.segment9.id,
                'segment10': procurement_line.segment10.id,
                'year_type': self.year_type,
                'account_id': procurement_line.budget_code_id.id,
                'current_year_approved': procurement_line.estimated_amounts,
            })

        if not vals_list:
            raise ValidationError(_("No matching procurement lines found."))

        self.env['budget.preparation.l2'].create(vals_list)
    
    def action_fetch_history_data_current(self):
        budget_preparation = self.env['budget.preparation']
        FiscalYear = self.env['account.fiscal.year']
    
        for rec in self:
            fy = rec.preparation_id.fiscal_year_id
            ceiling_type = rec.preparation_id.budget_ceiling_type_id
            if not fy:
                continue
    
            fy_year_2 = fy.date_from - relativedelta(years=2)
            fy_start_date_2 = fy_year_2.replace(month=1, day=1)
            fy_end_date_2 = fy_year_2.replace(month=12, day=31)
    
            fy_year_1 = fy.date_from - relativedelta(years=1)
            fy_start_date_1 = fy_year_1.replace(month=1, day=1)
            fy_end_date_1 = fy_year_1.replace(month=12, day=31)
    
            fy2 = FiscalYear.search([
                ('date_from', '>=', fy_start_date_2),
                ('date_to', '<=', fy_end_date_2)
            ], limit=1)
    
            fy1 = FiscalYear.search([
                ('date_from', '>=', fy_start_date_1),
                ('date_to', '<=', fy_end_date_1)
            ], limit=1)
    
            for line in rec.budget_preparation_l2_current_ids:
                account = line.account_id
    
                fy2_preparation = budget_preparation.search([
                    ('fiscal_year_id', '=', fy2.id),
                    ('budget_ceiling_type_id', '=', ceiling_type.id),
                    ('segment1', '=', line.budget_preparation_l1_id.preparation_id.segment1.id)
                ], limit=1)
    
                fy1_preparation = budget_preparation.search([
                    ('fiscal_year_id', '=', fy1.id),
                    ('budget_ceiling_type_id', '=', ceiling_type.id),
                    ('segment1', '=', line.budget_preparation_l1_id.preparation_id.segment1.id)
                ], limit=1)
    
                prep_line_fy2 = fy2_preparation.preparation_l1_ids.filtered(lambda l: l.account_id == account)
                prep_fy2_l2 = prep_line_fy2.mapped('budget_preparation_l2_current_ids').filtered(
                    lambda l: l.account_id == account
                    and l.segment2 == line.segment2
                    and l.segment3 == line.segment3
                    and l.segment4 == line.segment4
                    and l.segment5 == line.segment5
                    and l.segment6 == line.segment6
                    and l.segment7 == line.segment7
                    and l.segment8 == line.segment8
                    and l.segment9 == line.segment9
                    and l.segment10 == line.segment10
                )
                fy2_amount = sum(prep_fy2_l2.mapped('amount'))
    
                prep_line_fy1 = fy1_preparation.preparation_l1_ids.filtered(lambda l: l.account_id == account)
                prep_fy1_l2 = prep_line_fy1.mapped('budget_preparation_l2_current_ids').filtered(
                    lambda l: l.account_id == account
                    and l.segment2 == line.segment2
                    and l.segment3 == line.segment3
                    and l.segment4 == line.segment4
                    and l.segment5 == line.segment5
                    and l.segment6 == line.segment6
                    and l.segment7 == line.segment7
                    and l.segment8 == line.segment8
                    and l.segment9 == line.segment9
                    and l.segment10 == line.segment10
                )
                fy1_amount = sum(prep_fy1_l2.mapped('amount'))
    
                line.y_minus_1_approved = fy1_amount
                line.y_minus_2_approved = fy2_amount
    
                aml_domain = [
                    ('account_id', '=', account.id),
                    ('date', '>=', fy_start_date_2),
                    ('date', '<=', fy_end_date_2),
                    ('move_id.state', '=', 'posted'),
                ]
                if line.segment1:
                    aml_domain.append(('move_id.segment1', '=', line.segment1.id))
                if line.segment2:
                    aml_domain.append(('move_id.segment2', '=', line.segment2.id))
                if line.segment3:
                    aml_domain.append(('move_id.segment3', '=', line.segment3.id))
                if line.segment4:
                    aml_domain.append(('move_id.segment4', '=', line.segment4.id))
                if line.segment5:
                    aml_domain.append(('move_id.segment5', '=', line.segment5.id))
                if line.segment6:
                    aml_domain.append(('move_id.segment6', '=', line.segment6.id))
                if line.segment7:
                    aml_domain.append(('move_id.segment7', '=', line.segment7.id))
                if line.segment8:
                    aml_domain.append(('move_id.segment8', '=', line.segment8.id))
                if line.segment9:
                    aml_domain.append(('move_id.segment9', '=', line.segment9.id))
                if line.segment10:
                    aml_domain.append(('move_id.segment10', '=', line.segment10.id))
    
                aml_data = self.env['account.move.line'].read_group(
                    aml_domain, ['debit', 'credit'], []
                )
    
                balance = aml_data[0]['debit'] - aml_data[0]['credit'] if aml_data else 0.0
                line.y_minus_2_actual = balance
    
    def action_fetch_history_data_plus_1(self):
        budget_preparation = self.env['budget.preparation']
        FiscalYear = self.env['account.fiscal.year']
    
        for rec in self:
            fy = rec.preparation_id.fiscal_year_id
            ceiling_type = rec.preparation_id.budget_ceiling_type_id
            if not fy:
                continue
    
            fy_year_2 = fy.date_from - relativedelta(years=1)
            fy_start_date_2 = fy_year_2.replace(month=1, day=1)
            fy_end_date_2 = fy_year_2.replace(month=12, day=31)
    
            fy_year_1 = fy.date_from
            fy_start_date_1 = fy_year_1.replace(month=1, day=1)
            fy_end_date_1 = fy_year_1.replace(month=12, day=31)
    
            fy1 = FiscalYear.search([
                ('date_from', '>=', fy_start_date_1),
                ('date_to', '<=', fy_end_date_1)
            ], limit=1)
    
            fy2 = FiscalYear.search([
                ('date_from', '>=', fy_start_date_2),
                ('date_to', '<=', fy_end_date_2)
            ], limit=1)
    
            for line in rec.budget_preparation_l2_fy1_ids:
                account = line.account_id
    
                fy2_preparation = budget_preparation.search([
                    ('fiscal_year_id', '=', fy2.id),
                    ('budget_ceiling_type_id', '=', ceiling_type.id),
                    ('segment1', '=', line.budget_preparation_l1_id.preparation_id.segment1.id)
                ], limit=1)
    
                fy1_preparation = budget_preparation.search([
                    ('fiscal_year_id', '=', fy1.id),
                    ('budget_ceiling_type_id', '=', ceiling_type.id),
                    ('segment1', '=', line.budget_preparation_l1_id.preparation_id.segment1.id)
                ], limit=1)
    
                prep_line_fy2 = fy2_preparation.preparation_l1_ids.filtered(lambda l: l.account_id == account)
                prep_fy2_l2 = prep_line_fy2.mapped('budget_preparation_l2_current_ids').filtered(
                    lambda l: l.account_id == account
                    and l.segment2 == line.segment2
                    and l.segment3 == line.segment3
                    and l.segment4 == line.segment4
                    and l.segment5 == line.segment5
                    and l.segment6 == line.segment6
                    and l.segment7 == line.segment7
                    and l.segment8 == line.segment8
                    and l.segment9 == line.segment9
                    and l.segment10 == line.segment10
                )
                fy2_amount = sum(prep_fy2_l2.mapped('amount'))
    
                prep_line_fy1 = fy1_preparation.preparation_l1_ids.filtered(lambda l: l.account_id == account)
                prep_fy1_l2 = prep_line_fy1.mapped('budget_preparation_l2_current_ids').filtered(
                    lambda l: l.account_id == account
                    and l.segment2 == line.segment2
                    and l.segment3 == line.segment3
                    and l.segment4 == line.segment4
                    and l.segment5 == line.segment5
                    and l.segment6 == line.segment6
                    and l.segment7 == line.segment7
                    and l.segment8 == line.segment8
                    and l.segment9 == line.segment9
                    and l.segment10 == line.segment10
                )
                fy1_amount = sum(prep_fy1_l2.mapped('amount'))
    
                line.y_minus_1_approved = fy1_amount
                line.y_minus_2_approved = fy2_amount
    
    def action_fetch_history_data_plus_2(self):
        budget_preparation = self.env['budget.preparation']
        FiscalYear = self.env['account.fiscal.year']
    
        for rec in self:
            fy = rec.preparation_id.fiscal_year_id
            ceiling_type = rec.preparation_id.budget_ceiling_type_id
            if not fy:
                continue
    
            fy_year_2 = fy.date_from
            fy_start_date_2 = fy_year_2.replace(month=1, day=1)
            fy_end_date_2 = fy_year_2.replace(month=12, day=31)
    
            fy_year_1 = fy.date_from + relativedelta(years=1)
            fy_start_date_1 = fy_year_1.replace(month=1, day=1)
            fy_end_date_1 = fy_year_1.replace(month=12, day=31)
    
            fy1 = FiscalYear.search([
                ('date_from', '>=', fy_start_date_1),
                ('date_to', '<=', fy_end_date_1)
            ], limit=1)
    
            fy2 = FiscalYear.search([
                ('date_from', '>=', fy_start_date_2),
                ('date_to', '<=', fy_end_date_2)
            ], limit=1)
    
            for line in rec.budget_preparation_l2_fy2_ids:
                account = line.account_id
    
                fy2_preparation = budget_preparation.search([
                    ('fiscal_year_id', '=', fy2.id),
                    ('budget_ceiling_type_id', '=', ceiling_type.id),
                    ('segment1', '=', line.budget_preparation_l1_id.preparation_id.segment1.id)
                ], limit=1)
    
                fy1_preparation = budget_preparation.search([
                    ('fiscal_year_id', '=', fy1.id),
                    ('budget_ceiling_type_id', '=', ceiling_type.id),
                    ('segment1', '=', line.budget_preparation_l1_id.preparation_id.segment1.id)
                ], limit=1)
    
                prep_line_fy2 = fy2_preparation.preparation_l1_ids.filtered(lambda l: l.account_id == account)
                prep_fy2_l2 = prep_line_fy2.mapped('budget_preparation_l2_current_ids').filtered(
                    lambda l: l.account_id == account
                    and l.segment2 == line.segment2
                    and l.segment3 == line.segment3
                    and l.segment4 == line.segment4
                    and l.segment5 == line.segment5
                    and l.segment6 == line.segment6
                    and l.segment7 == line.segment7
                    and l.segment8 == line.segment8
                    and l.segment9 == line.segment9
                    and l.segment10 == line.segment10
                )
                fy2_amount = sum(prep_fy2_l2.mapped('amount'))
    
                prep_line_fy1 = fy1_preparation.preparation_l1_ids.filtered(lambda l: l.account_id == account)
                prep_fy1_l2 = prep_line_fy1.mapped('budget_preparation_l2_current_ids').filtered(
                    lambda l: l.account_id == account
                    and l.segment2 == line.segment2
                    and l.segment3 == line.segment3
                    and l.segment4 == line.segment4
                    and l.segment5 == line.segment5
                    and l.segment6 == line.segment6
                    and l.segment7 == line.segment7
                    and l.segment8 == line.segment8
                    and l.segment9 == line.segment9
                    and l.segment10 == line.segment10
                )
                fy1_amount = sum(prep_fy1_l2.mapped('amount'))
    
                line.y_minus_1_approved = fy1_amount
                line.y_minus_2_approved = fy2_amount

    
    
    @api.constrains(
    'budget_preparation_l2_current_ids',
    'budget_preparation_l2_current_ids.current_year_approved',

    'budget_preparation_l2_fy1_ids',
    'budget_preparation_l2_fy1_ids.plus_1_approved',

    'budget_preparation_l2_fy2_ids',
    'budget_preparation_l2_fy2_ids.plus_2_approved',
    )
    def _check_proposed_ceiling_limit(self):
        for rec in self:
    
            fy = rec.preparation_id.fiscal_year_id
            year = fy.date_from.year if fy and fy.date_from else False
    
            # CURRENT
            total_current = sum(
                line.current_year_approved or 0.0
                for line in rec.budget_preparation_l2_current_ids
            )
    
            if total_current > (rec.total_deviation_amount or 0.0):
                raise ValidationError(_(
                    "%s amount exceeds allowed deviation amount. "
                    "Please add additional amount in Additional Details."
                ) % year)
    
            # FY+1
            total_fy1 = sum(
                line.plus_1_approved or 0.0
                for line in rec.budget_preparation_l2_fy1_ids
            )
    
            if total_fy1 > (rec.total_deviation_amount_f1 or 0.0):
                raise ValidationError(_(
                    "%s amount exceeds allowed deviation amount. "
                    "Please add additional amount in Additional Details."
                ) % (year + 1))
    
            # FY+2
            total_fy2 = sum(
                line.plus_2_approved or 0.0
                for line in rec.budget_preparation_l2_fy2_ids
            )
    
            if total_fy2 > (rec.total_deviation_amount_f2 or 0.0):
                raise ValidationError(_(
                    "%s amount exceeds allowed deviation amount. "
                    "Please add additional amount in Additional Details."
                ) % (year + 2))
            
            
            
    @api.depends(
        'proposed_ceiling_amount',
        'proposed_ceiling_amount_fy1',
        'proposed_ceiling_amount_fy2',
        'budget_preparation_l2_ids.current_year_approved',
        'budget_preparation_l2_ids.plus_1_approved',
        'budget_preparation_l2_ids.plus_2_approved',
        'budget_preparation_l2_ids.year_type',
        'budget_preparation_l2_ids.segment1.off_budget',
        'budget_preparation_l2_ids.segment2.off_budget',
        'budget_preparation_l2_ids.segment3.off_budget',
        'budget_preparation_l2_ids.segment4.off_budget',
        'budget_preparation_l2_ids.segment5.off_budget',
        'budget_preparation_l2_ids.segment6.off_budget',
        'budget_preparation_l2_ids.segment7.off_budget',
        'budget_preparation_l2_ids.segment8.off_budget',
        'budget_preparation_l2_ids.segment9.off_budget',
        'budget_preparation_l2_ids.segment10.off_budget',
    )
    def _compute_balance(self):
        segment_fields = [f'segment{i}' for i in range(1, 11)]
        for rec in self:

            current_total = 0.0
            fy1_total = 0.0
            fy2_total = 0.0
            off_budget_current = 0.0
            off_budget_fy1 = 0.0
            off_budget_fy2 = 0.0

            for line in rec.budget_preparation_l2_ids:
                is_off_budget = any(
                    getattr(line, seg).off_budget
                    for seg in segment_fields
                    if getattr(line, seg)
                )

                # Current Year
                if line.year_type == 'current':
                    amt = line.current_year_approved or 0.0
                    if is_off_budget:
                        off_budget_current += amt
                    else:
                        current_total += amt
                
                # FY1 amount comes from same current line
                if line.plus_1_approved:
                    amt = line.plus_1_approved or 0.0
                    if is_off_budget:
                        off_budget_fy1 += amt
                    else:
                        fy1_total += amt
                
                # FY2 amount comes from same current line
                if line.plus_2_approved:
                    amt = line.plus_2_approved or 0.0
                    if is_off_budget:
                        off_budget_fy2 += amt
                    else:
                        fy2_total += amt

            rec.balance = rec.proposed_ceiling_amount - current_total
            rec.balance_fy1 = rec.proposed_ceiling_amount_fy1 - fy1_total
            rec.balance_fy2 = rec.proposed_ceiling_amount_fy2 - fy2_total
            rec.off_budget_amount = off_budget_current
            rec.off_budget_amount_fy1 = off_budget_fy1
            rec.off_budget_amount_fy2 = off_budget_fy2
    
    
    
    @api.depends('preparation_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.preparation_id.fiscal_year_id
            year = None
            if fy:
                # Use date_from to get the fiscal year
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            # rec.label_proposed_ceiling_amount = f"{year} Proposed Amount" if year else "FY Proposed Amount"
            # rec.label_proposed_ceiling_amount_fy1 = f"{year + 1} Proposed Amount" if year else "FY+1 Proposed Amount"
            # rec.label_proposed_ceiling_amount_fy2 = f"{year + 2} Proposed Amount" if year else "FY+2 Proposed Amount"
            
            rec.label_proposed_ceiling_amount = f"{year}" if year else "FY"
            rec.label_proposed_ceiling_amount_fy1 = f"{year + 1}" if year else "FY+1"
            rec.label_proposed_ceiling_amount_fy2 = f"{year + 2}" if year else "FY+2"

            # rec.label_fy_planned_amount = f"{year} Planned Amount" if year else "FY Planned Amount"
            # rec.label_fy_requested_amount = f"{year} Requested Amount" if year else "FY Requested Amount"
            # rec.label_plus_1_projected_amount  = f"{year + 1} Projected Amount" if year else "FY+1 Projected Amount"
            # rec.label_plus_1_requested_amount  = f"{year + 1} Requested Amount" if year else "FY+1 Requested Amount"
            # rec.label_plus_2_projected_amount  = f"{year + 2} Projected Amount" if year else "FY+2 Projected Amount"
            # rec.label_plus_2_requested_amount  = f"{year + 2} Requested Amount" if year else "FY+2 Requested Amount"


    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)] 
            rec.account_chapter_domain = json.dumps(domain)


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        form_meta = res['views'].get('form')
        if not form_meta:
            return res

        arch_str = form_meta.get('arch')
        if not arch_str:
            return res

        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        
        for node in arch.xpath("//field"):
            field_name = node.get("name")
        
            if not field_name or not field_name.startswith("segment"):
                continue
        
            is_l2_o2m = node.xpath(
                "ancestor::field[@name='budget_preparation_l2_current_ids' or "
                "@name='budget_preparation_l2_fy1_ids' or "
                "@name='budget_preparation_l2_fy2_ids' or "
                "@name='additional_details_ids']"
                
            )
        
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1
            )
        
            
            if plan:
                node.set("string", plan.name or field_name.capitalize())
        
            
            if field_name == "segment1":
                continue
        
            
            if is_l2_o2m:
                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    modifiers = json.loads(node.get('modifiers') or '{}')
                    modifiers['invisible'] = True
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue
        
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                modifiers = json.loads(node.get('modifiers') or '{}')
                modifiers['invisible'] = True
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
        
            
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids
            
            if allowed_ids:
                node.set(
                    "domain",
                    f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]"
                )
            else:
                node.set(
                    "domain",
                    f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
                )

        

        form_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    
    
   
    
    def action_open_l2(self):
        self.ensure_one()

    
        action = self.env["ir.actions.actions"]._for_xml_id(
            "tbip_budget_control.action_budget_preparation_l1_l2"
        )
        action["res_id"] = self.id
    
        action["context"] = {
            **self.env.context,
            "show_parent_account": True,
        }

        return action    
    

    
    def _open_year_detail(self, year_type):
        self.ensure_one()    
        action_map = {
            'current': 'tbip_budget_control.action_budget_preparation_l1_current',
            'plus_1':  'tbip_budget_control.action_budget_preparation_l1_fy1',
            'plus_2':  'tbip_budget_control.action_budget_preparation_l1_fy2',
        }   
        # action = self.env.ref(action_map[year_type]).read()[0]  
        action = self.env['ir.actions.act_window']._for_xml_id(action_map[year_type])
        action['res_id'] = self.id
        self.year_type = year_type
        action['context'] = {
            **self.env.context,           
            'default_year_type': year_type,
            'year_type': year_type,
            
        }  
        return action

    def action_open_l2_current(self):
        return self._open_year_detail('current')

    def action_open_l2_fy1(self):
        return self._open_year_detail('plus_1')

    def action_open_l2_fy2(self):
        return self._open_year_detail('plus_2')
    
        
        
    @api.depends("budget_preparation_l2_ids.fy_requested_amount")
    def _compute_requested_amount(self):
        for rec in self:
            rec.fy_requested_amount = sum(
                rec.budget_preparation_l2_ids.mapped("fy_requested_amount")
            )
            
    @api.depends("fy_planned_amount","budget_preparation_l2_ids.fy_requested_amount")
    def _compute_remaining_amount(self):
        for rec in self:
            total_l2 = sum(
                rec.budget_preparation_l2_ids.mapped("fy_requested_amount")
            )
            rec.remaining_amount = rec.fy_planned_amount - total_l2


    def action_load_l2_current(self):
        self._load_l2('current')

    def action_load_l2_fy1(self):
        self._load_l2('plus_1')

    def action_load_l2_fy2(self):
        self._load_l2('plus_2')


    def _load_l2(self, year_type):
        pass
        # self.ensure_one()

       
    def action_export_l2_template(self, line_filter=None, allow_empty=False, fill_in_rows=0, filename_prefix=None):
        self.ensure_one()

        import io, base64
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, Protection
        from openpyxl.utils import get_column_letter
        from odoo.exceptions import UserError

        year_type = self.env.context.get('year_type') or 'current'
        year_labels = {'current': 'Current FY', 'plus_1': 'FY + 1', 'plus_2': 'FY + 2'}
        year_label = year_labels.get(year_type, year_type)

        # Resolve the real calendar year for the chosen year_type (used in the
        # sheet title and the download filename).
        export_year = ''
        _fy = self.preparation_id.fiscal_year_id if self.preparation_id else False
        if _fy and _fy.name and str(_fy.name).strip().isdigit():
            export_year = str(int(str(_fy.name).strip())
                              + {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(year_type, 0))

        account = self.account_id.with_context(show_parent_account=True)
        account_code = account.code or 'NO_ACCOUNT'
        account_name = account.name or ''

        lines = self.env['budget.preparation.l2'].search([
            ('budget_preparation_l1_id', '=', self.id),
            ('year_type', '=', year_type),
        ])

        # Optional row filter (e.g. DMFAS = debt receipt / debt payment only)
        if line_filter is not None:
            lines = lines.filtered(line_filter)

        # =========================
        # STYLES
        # =========================
        wb = Workbook()
        ws = wb.active
        ws.title = 'L2 Budget Details'

        header_font  = Font(bold=True, color='FFFFFF', size=11)
        header_fill  = PatternFill(start_color='4472C4', fill_type='solid')
        title_fill   = PatternFill(start_color='1F3864', fill_type='solid')
        locked_font  = Font(color='1F3864')
        locked_fill  = PatternFill(start_color='E2EFDA', fill_type='solid')
        edit_fill    = PatternFill(start_color='FFFDE7', fill_type='solid')
        thin_border  = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin'),
        )
        center = Alignment(horizontal='center')
        left   = Alignment(horizontal='left')
        right  = Alignment(horizontal='right')

        # =========================
        # TITLE ROW
        # =========================
        if filename_prefix:
            ws['A1'] = f"{filename_prefix} {export_year}".strip()
        else:
            ws['A1'] = f"L2 Budget Preparation — [{account_code}] {account_name} — {year_label}"
        ws['A1'].font = Font(bold=True, color='FFFFFF', size=12)
        ws['A1'].fill = title_fill
        ws['A1'].alignment = center
        ws.row_dimensions[1].height = 24

        # =========================
        # AMOUNT COLUMN MODEL
        # =========================
        # Four fixed descriptor columns, then the editable amount columns.
        # The amount columns map a header label -> l2 field name. Labels carry
        # the real year derived from fiscal_year + year_type, mirroring the UI.
        import re as _re
        _by = None
        _fy2 = self.preparation_id.fiscal_year_id if self.preparation_id else False
        if _fy2:
            if _fy2.date_from:
                _by = _fy2.date_from.year
            elif _fy2.date_to:
                _by = _fy2.date_to.year
            elif _fy2.name:
                # Pull the first 4-digit year out of the name (handles
                # "FY2027", "2026/2027", "Budget Year 2027", etc.)
                _m = _re.search(r'(\d{4})', str(_fy2.name))
                if _m:
                    _by = int(_m.group(1))
        _off = {'current': 0, 'plus_1': 1, 'plus_2': 2}.get(year_type, 0)

        def _yr(delta):
            # Always return a concrete year. If the fiscal year couldn't be
            # resolved at all, fall back to the current calendar year so the
            # headers still show real years, never 'FY-1'/'FY+1'.
            base = _by if _by is not None else fields.Date.today().year
            return base + _off + delta

        # (header label, l2 field name) — headers always show the actual years.
        amount_cols = [
            (f"{_yr(-2)} Approved", 'y_minus_2_approved'),
            (f"{_yr(-2)} Actual",   'y_minus_2_actual'),
            (f"{_yr(-1)} Approved", 'y_minus_1_approved'),
            (f"{_yr(0)} Approved",  'current_year_approved'),
            (f"{_yr(1)} Approved",  'plus_1_approved'),
            (f"{_yr(2)} Approved",  'plus_2_approved'),
        ]

        FIXED_COLS = ['Org Code', 'Organization', 'Account Code', 'Account Name']
        n_fixed = len(FIXED_COLS)                 # 4
        first_amt_col = n_fixed + 1               # column 5
        last_col = n_fixed + len(amount_cols)     # 11
        last_col_letter = get_column_letter(last_col)

        # =========================
        # TITLE ROW (re-merge to full width)
        # =========================
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)

        # =========================
        # HEADERS (row 3)
        # =========================
        headers = FIXED_COLS + [lbl for lbl, _f in amount_cols]
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=3, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = thin_border
        ws.row_dimensions[3].height = 20

        # =========================
        # DATA (rows from 4)
        # =========================
        for row_idx, l in enumerate(lines, 4):
            acc = l.account_id.with_context(show_parent_account=True) if l.account_id else None
            fixed_vals = [
                l.segment1.code if l.segment1 else '',
                l.segment1.name if l.segment1 else '',
                acc.code if acc else '',
                acc.name if acc else '',
            ]
            for col, val in enumerate(fixed_vals, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                cell.border = thin_border
                cell.font = locked_font
                cell.fill = locked_fill
                cell.alignment = left
                # All data cells are editable now (only the header row is locked).
                cell.protection = Protection(locked=False)
                # Org Code (1) and Account Code (3) are codes, not numbers:
                # force Text so long values never render as 1E+15.
                if col in (1, 3):
                    cell.number_format = '@'
            for j, (lbl, fname) in enumerate(amount_cols):
                cell = ws.cell(row=row_idx, column=first_amt_col + j,
                               value=(l[fname] or 0.0))
                cell.border = thin_border
                cell.fill = edit_fill
                cell.alignment = right
                cell.number_format = '#,##0.00'
                cell.protection = Protection(locked=False)

        # =========================
        # BLANK FILL-IN ROWS
        # =========================
        # Always provide editable blank rows (whether or not data exists) so the
        # user can add as many new rows as needed. Default is 100; the user can
        # insert more directly in the spreadsheet (row insertion is allowed).
        DEFAULT_FILL_ROWS = 100
        blank_rows = max(fill_in_rows, DEFAULT_FILL_ROWS)

        start_blank = len(lines) + 4
        for i in range(blank_rows):
            row_idx = start_blank + i
            for col in range(1, last_col + 1):
                cell = ws.cell(row=row_idx, column=col)
                cell.border = thin_border
                cell.fill = edit_fill
                cell.protection = Protection(locked=False)
                if col >= first_amt_col:
                    cell.alignment = right
                    cell.number_format = '#,##0.00'
                else:
                    cell.alignment = left
                    if col in (1, 3):
                        cell.number_format = '@'

        # =========================
        # AUTO COLUMN WIDTH
        # =========================
        # Set a comfortable initial width per column from its content, with NO
        # maximum cap and NO forced restriction — the user is free to resize
        # columns to any width (sheet protection allows formatting columns).
        for col in ws.columns:
            col_idx = col[0].column
            col_letter = get_column_letter(col_idx)
            max_len = 0
            for cell in col:
                try:
                    if cell.value in (None, ''):
                        continue
                    if isinstance(cell.value, (int, float)):
                        display = f"{cell.value:,.2f}"
                    else:
                        display = str(cell.value)
                    max_len = max(max_len, len(display))
                except Exception:
                    pass
            # Comfortable default; no cap so wide content is fully visible.
            ws.column_dimensions[col_letter].width = max(max_len + 4, 15)

        # =========================
        # FILTER + FREEZE
        # =========================
        _total_data_rows = len(lines) + blank_rows
        ws.auto_filter.ref = f"A3:{last_col_letter}{_total_data_rows + 3}"
        ws.freeze_panes = 'A4'

        # =========================
        # INSTRUCTIONS
        # =========================
        note_row = len(lines) + blank_rows + 5

        ws.cell(note_row, 1, 'INSTRUCTIONS:').font = Font(bold=True, color='4472C4')
        instructions = [
            'All cells are editable except the header row. Enter numeric values in the amount columns.',
            'You may add as many rows as you need (insert rows anywhere above this note).',
            'Org Code and Account Code must be existing values already in the system.',
            'Only numeric values accepted in the amount columns. Text will cause import errors.',
            f'Data: l2 | {year_type} | {account_code}',
        ]
        for i, text in enumerate(instructions):
            ws.cell(note_row + 1 + i, 1, f'• {text}')

        # =========================
        # NO SHEET PROTECTION
        # =========================
        # The whole sheet is fully editable: the user can select and edit any
        # cell, resize columns/rows, and insert/delete as many rows as needed.
        # We deliberately leave the sheet unprotected so nothing is blocked.
        ws.protection.sheet = False

        # =========================
        # SAVE & RETURN
        # =========================
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        safe_account = account_code.replace('/', '_')

        if filename_prefix:
            # e.g. "DMFAS Template 2027.xlsx"
            filename = f"{filename_prefix} {export_year}".strip() + ".xlsx"
        else:
            filename = f"L2_Template_{safe_account}_{year_type}.xlsx" 

        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(buf.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
    def action_open_import_l2_wizard(self):
        year_type = self.env.context.get('year_type')

        if not year_type:
            raise UserError("Year type not provided")

        return {
            'type': 'ir.actions.act_window',
            'name': 'Import L2 Template',
            'res_model': 'budget.preparation.l2.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_l1_id': self.id,
                'default_year_type': year_type,
            }
        }

    def action_export_dmfas_l2_template(self):
        """DMFAS Data template for L2 detail lines. Exports ONLY lines whose
        sub-group group type is debt receipt / debt payment. If none exist,
        exports an empty template for the user to fill in."""
        self.ensure_one()
        dmfas_filter = lambda l: (
            l.account_sub_chapter_id.chapter_type in ('debt_receipt', 'debt_payment')
        )
        return self.action_export_l2_template(
            line_filter=dmfas_filter,
            allow_empty=True,
            filename_prefix='DMFAS Template',
        )

    def action_open_dmfas_import_l2_wizard(self):
        """Import the DMFAS L2 template. Reuses the same L2 import wizard —
        it matches rows the same way, so the round-trip is identical."""
        year_type = self.env.context.get('year_type')
        if not year_type:
            raise UserError(_("Year type not provided"))
        return {
            'type': 'ir.actions.act_window',
            'name': 'Import DMFAS Data',
            'res_model': 'budget.preparation.l2.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_l1_id': self.id,
                'default_year_type': year_type,
                'default_import_mode': 'dmfas',
            }
        }

    def action_export_payroll_l2_template(self):
        """Payroll Data template for L2 detail lines. Exports ONLY lines whose
        sub-group is flagged Salary & Allowances. If none exist, exports an
        empty template for the user to fill in."""
        self.ensure_one()
        payroll_filter = lambda l: bool(
            getattr(l.account_sub_chapter_id, 'is_salary_allowance', False)
            or getattr(
                l.account_id.with_context(show_parent_account=True).account_chapter_id,
                'is_salary_allowance', False,
            )
        )
        return self.action_export_l2_template(
            line_filter=payroll_filter,
            allow_empty=True,
            filename_prefix='Payroll Template',
        )

    def action_open_payroll_import_l2_wizard(self):
        """Import the Payroll L2 template. Reuses the same L2 import wizard in
        'payroll' mode, so only Salary & Allowances accounts are accepted."""
        year_type = self.env.context.get('year_type')
        if not year_type:
            raise UserError(_("Year type not provided"))
        return {
            'type': 'ir.actions.act_window',
            'name': 'Import Payroll Data',
            'res_model': 'budget.preparation.l2.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_l1_id': self.id,
                'default_year_type': year_type,
                'default_import_mode': 'payroll',
            }
        }

    def action_open_payroll_chooser(self):
        """Ask the user whether to Export or Import the Payroll template."""
        self.ensure_one()
        year_type = self.env.context.get('year_type')
        if not year_type:
            raise UserError(_("Year type not provided"))
        return {
            'type': 'ir.actions.act_window',
            'name': 'Payroll Data',
            'res_model': 'budget.preparation.payroll.chooser',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_l1_id': self.id,
                'default_year_type': year_type,
            }
        }

    def action_load_sectors(self):
        self.ensure_one()
        existing_sector_ids = set(self.sector_ids.mapped('sector_id').ids)
        sectors = self.env['organization.sector'].search([], order="id")
        lines = [(4, line.id) for line in self.sector_ids]
        for sector in sectors:
            if sector.id not in existing_sector_ids:
                lines.append((0, 0, {'sector_id': sector.id}))
        self.sector_ids = lines
        self.sector_ids._compute_strategic_percentages()
        self.sector_ids._compute_allocated_amount()

    def action_fetch_segments(self):
        self.ensure_one()

        preparation   = self.preparation_id
        fiscal_year   = preparation.fiscal_year_id
        ceiling_type  = preparation.budget_ceiling_type_id
        segment1      = self.segment1
        account       = self.account_id

        if not (fiscal_year and segment1 and account):
            raise UserError(_("Fiscal Year, Segment1 and Account are required."))

        tier_level = segment1.tier_type_id.tier
        used_prep_domain = [
            ('fiscal_year_id', '=', fiscal_year.id),
            ('id', '!=', preparation.id),
        ]
        if ceiling_type:
            used_prep_domain.append(('budget_ceiling_type_id', '=', ceiling_type.id))

        used_segment1_ids = set(
            self.env['budget.preparation'].search(used_prep_domain).mapped('segment1').ids
        )

        # Append mode: skip seg1..seg10 combos already present on this L1
        existing_keys = {
            (l2.segment1.id, l2.segment2.id, l2.segment3.id, l2.segment4.id,
             l2.segment5.id, l2.segment6.id, l2.segment7.id, l2.segment8.id,
             l2.segment9.id, l2.segment10.id)
            for l2 in self.budget_preparation_l2_ids
        }

        seg_aggregation = {}

        def _add(rec):
            if rec.segment1.id in used_segment1_ids:
                return
            key = (
                rec.segment1.id, rec.segment2.id, rec.segment3.id, rec.segment4.id,
                rec.segment5.id, rec.segment6.id, rec.segment7.id, rec.segment8.id,
                rec.segment9.id, rec.segment10.id,
            )
            if key in existing_keys or key in seg_aggregation:
                return
            seg_aggregation[key] = {
                'segment1':  rec.segment1.id,
                'segment2':  rec.segment2.id,
                'segment3':  rec.segment3.id,
                'segment4':  rec.segment4.id,
                'segment5':  rec.segment5.id,
                'segment6':  rec.segment6.id,
                'segment7':  rec.segment7.id,
                'segment8':  rec.segment8.id,
                'segment9':  rec.segment9.id,
                'segment10': rec.segment10.id,
            }

        # -------- Tier 2 source (runs for both T2 and T1 orgs) --------
        # T1 org selected -> match T2 line-orgs that are descendants of segment1
        # T2 org selected -> exact match on segment1
        if tier_level == '1':
            allowed_org_ids = set(self.env['account.analytic.account'].search([
                ('id', 'child_of', segment1.id),
            ]).ids)
        else:
            allowed_org_ids = {segment1.id}

        Tier2 = self.env['budget.ceiling.tier2']
        tier2_domain = [
            ('fiscal_year_id', '=', fiscal_year.id),
            ('state', '=', 'approved'),
        ]
        if tier_level == '1':
            tier2_domain.append(('segment1', '=', segment1.id))
        if ceiling_type:
            tier2_domain.append(('budget_ceiling_type_id', '=', ceiling_type.id))
        if 'x_active' in Tier2._fields:
            tier2_domain.append(('x_active', '=', True))
        elif 'active' in Tier2._fields:
            tier2_domain.append(('active', '=', True))

        tier2_records = Tier2.search(tier2_domain)

        tier2_records = self.env['budget.ceiling.tier2'].search(tier2_domain)
        for tier in tier2_records:
            for line in tier.line_ids:
                if line.account_id.id != account.id:
                    continue
                for orgs in (line.organization_detail_ids,
                             line.organization_fy1_ids,
                             line.organization_fy2_ids):
                    for org in orgs:
                        if org.segment1.id not in allowed_org_ids:
                            continue
                        _add(org)

        # -------- Tier 1 source (only when this L1's segment1 is a T1 org) --------
        if tier_level == '1':
            layer = segment1.tier_type_id.layer
            field_map = {
                'general': ['detail_general_ids', 'detail_general_fy1_ids', 'detail_general_fy2_ids'],
                'central': ['detail_central_ids', 'detail_central_fy1_ids', 'detail_central_fy2_ids'],
                'local':   ['detail_local_ids',   'detail_local_fy1_ids',   'detail_local_fy2_ids'],
            }
            detail_fields = field_map.get(layer, [])

            Tier1 = self.env['budget.ceiling.tier1']
            tier1_domain = [
                ('fiscal_year_id', '=', fiscal_year.id),
                ('budget_ceiling_type_id', '=', ceiling_type.id),
                ('state', '=', 'approved'),
            ]
            if 'x_active' in Tier1._fields:
                tier1_domain.append(('x_active', '=', True))
            elif 'active' in Tier1._fields:
                tier1_domain.append(('active', '=', True))

            tier1_records = Tier1.search(tier1_domain)
            for tier in tier1_records:
                for line in tier.line_ids:
                    if ceiling_type and line.budget_ceiling_type_id != ceiling_type:
                        continue
                    for field_name in detail_fields:
                        for det in line[field_name]:
                            if det.segment1.id != segment1.id:
                                continue
                            if ceiling_type and det.budget_ceiling_type_id != ceiling_type:
                                continue
                            for acc in det.account_detail_ids:
                                if acc.account_id.id != account.id:
                                    continue
                                _add(acc)

        if not seg_aggregation:
            raise UserError(_("No new segment combinations found."))

        l2_vals_list = []
        for vals in seg_aggregation.values():
            vals.update({
                'budget_preparation_l1_id': self.id,
                # 'account_id': account.id,
            })
            l2_vals_list.append(vals)

        self.env['budget.preparation.l2'].create(l2_vals_list)
        return True


    


class BudgetPreparationL1SectorLine(models.Model):
    _name = 'budget.preparation.l1.sector.line'
    _description = 'Budget Preparation L1 Sector Line'

    preparation_l1_id = fields.Many2one(
        'budget.preparation.l1',
        string="Budget Preparation L1",
        required=True,
        ondelete='cascade'
    )

    sector_id = fields.Many2one(
        'organization.sector',
        required=True,
        string="Sector"
    )

    # code = fields.Char(related='sector_id.code', store=True)
    name = fields.Char(related='sector_id.name', store=True, string="Sector Name")
    # priority = fields.Integer(string="Priority", default=lambda self: self._get_next_seq())

    # Read minimum (%) from the Strategic Ceiling's sector line for this fiscal year
    fy_percentage = fields.Float(string="Minimum (%)", digits=(5, 4), store=True,compute='_compute_strategic_percentages')
    fy_plus_1_percentage = fields.Float(string="Minimum FY+1 (%)", digits=(5, 4),store=True,compute='_compute_strategic_percentages')
    fy_plus_2_percentage = fields.Float(string="Minimum FY+2 (%)", digits=(5, 4),store=True,compute='_compute_strategic_percentages')

    # Editable char field for allocated amount
    allocated_amount = fields.Float(string="Allocated",compute='_compute_allocated_amount')

    # Dynamic label for the percentage column header (e.g. "Minimum (%) - 2027")
    fy_percentage_label = fields.Char(
        compute='_compute_percentage_label',
        store=False
    )

    # Dynamic label for the allocated column header (e.g. "Allocated 2027")
    allocated_label = fields.Char(
        compute='_compute_percentage_label',
        store=False
    )

    allocated_label_plus_1 = fields.Char(
        compute='_compute_percentage_label',
        store=False
    )
    allocated_label_plus_2 = fields.Char(
        compute='_compute_percentage_label',
        store=False
    )

    fy_plus_1_percentage_label = fields.Char(
        compute='_compute_percentage_label',
        store=False
    )
    fy_plus_2_percentage_label = fields.Char(
        compute='_compute_percentage_label',
        store=False
    )


    allocated_amount = fields.Float(
        string="Allocated",
        compute='_compute_allocated_amount',
        store=True,
        digits=(5, 4),
    )

    allocated_amount_plus_1 = fields.Float(
        string="Allocated + 1",
        compute='_compute_allocated_amount',
        store=True,
        digits=(5, 4),
    )

    allocated_amount_plus_2 = fields.Float(
        string="Allocated + 2",
        compute='_compute_allocated_amount',
        store=True,
        digits=(5, 4),
    )

    @api.depends('preparation_l1_id.preparation_id.fiscal_year_id')
    def _compute_percentage_label(self):
        for rec in self:
            fy = rec.preparation_l1_id.preparation_id.fiscal_year_id
            year = None
            if fy:
                date = fy.date_from or fy.date_to
                if date:
                    year = date.year

            if year:
                rec.fy_percentage_label = f"Minimum (%) - {year}"
                rec.fy_plus_1_percentage_label = f"Minimum (%) - {year + 1}"
                rec.fy_plus_2_percentage_label = f"Minimum (%) - {year + 2}"
                rec.allocated_label = f"Allocated {year}"
                rec.allocated_label_plus_1 = f"Allocated {year + 1}"
                rec.allocated_label_plus_2 = f"Allocated {year + 2}"
            else:
                rec.fy_percentage_label = "Minimum (%)"
                rec.fy_plus_1_percentage_label = "Minimum (%) + 1"
                rec.fy_plus_2_percentage_label = "Minimum (%) + 2"
                rec.allocated_label = "Allocated"
                rec.allocated_label_plus_1 = "Allocated + 1"
                rec.allocated_label_plus_2 = "Allocated + 2"

    @api.depends(
        'preparation_l1_id.budget_preparation_l2_current_ids.current_year_approved',
        'preparation_l1_id.budget_preparation_l2_current_ids.plus_1_approved',
        'preparation_l1_id.budget_preparation_l2_current_ids.plus_2_approved',
        'preparation_l1_id.budget_preparation_l2_current_ids.segment1',
        'sector_id',
    )
    def _compute_allocated_amount(self):
        l1_ids = self.mapped('preparation_l1_id')
        for l1 in l1_ids:
            sector_lines = self.filtered(lambda s: s.preparation_l1_id.id == l1.id)
            current_lines = self.env['budget.preparation.l2'].search([
                ('budget_preparation_l1_id', '=', l1.id),
                ('year_type', '=', 'current'),
            ])

            # grand totals for each year
            grand_total_fy = sum(current_lines.mapped('current_year_approved'))
            grand_total_fy1 = sum(current_lines.mapped('plus_1_approved'))
            grand_total_fy2 = sum(current_lines.mapped('plus_2_approved'))

            # build segment1 → sector_id map once
            aa_to_sector = {
                aa.id: aa.sector_id.id if aa.sector_id else False
                for aa in current_lines.mapped('segment1')
            }

            # accumulate per-sector totals for all three years
            sector_totals_fy = {}
            sector_totals_fy1 = {}
            sector_totals_fy2 = {}
            for line in current_lines:
                sid = aa_to_sector.get(line.segment1.id, False) if line.segment1 else False
                if not sid:
                    continue
                sector_totals_fy[sid] = sector_totals_fy.get(sid, 0.0) + (line.current_year_approved or 0.0)
                sector_totals_fy1[sid] = sector_totals_fy1.get(sid, 0.0) + (line.plus_1_approved or 0.0)
                sector_totals_fy2[sid] = sector_totals_fy2.get(sid, 0.0) + (line.plus_2_approved or 0.0)

            for sl in sector_lines:
                sid = sl.sector_id.id
                # store as fraction — widget="percentage" multiplies by 100 for display
                sl.allocated_amount = round(sector_totals_fy.get(sid, 0.0) / grand_total_fy,
                                            6) if grand_total_fy else 0.0
                sl.allocated_amount_plus_1 = round(sector_totals_fy1.get(sid, 0.0) / grand_total_fy1,
                                                   6) if grand_total_fy1 else 0.0
                sl.allocated_amount_plus_2 = round(sector_totals_fy2.get(sid, 0.0) / grand_total_fy2,
                                                   6) if grand_total_fy2 else 0.0
    @api.depends(
        'sector_id',
        'preparation_l1_id.preparation_id.fiscal_year_id',
    )
    def _compute_strategic_percentages(self):
        for rec in self:
            rec.fy_percentage = 0.0
            rec.fy_plus_1_percentage = 0.0
            rec.fy_plus_2_percentage = 0.0

            fy = rec.preparation_l1_id.preparation_id.fiscal_year_id
            if not fy or not rec.sector_id:
                continue

            # Fetch the strategic ceiling for this fiscal year
            # (same pattern used in BudgetPreparationL1._compute_total_deviation)
            ceiling = self.env['budget.strategic.ceiling'].search([
                ('fiscal_year_id', '=', fy.id)
            ], limit=1)

            if not ceiling:
                continue

            # Find matching sector line on that ceiling
            sector_line = ceiling.sector_ids.filtered(
                lambda l: l.sector_id.id == rec.sector_id.id
            )

            if not sector_line:
                continue

            sl = sector_line[0]
            # fy_percentage on budget.strategic.sector.line is stored as a
            # fraction (widget="percentage" → 0.25 displays as 25%)
            rec.fy_percentage = sl.fy_percentage or 0.0
            rec.fy_plus_1_percentage = sl.fy_plus_1_percentage or 0.0
            rec.fy_plus_2_percentage = sl.fy_plus_2_percentage or 0.0