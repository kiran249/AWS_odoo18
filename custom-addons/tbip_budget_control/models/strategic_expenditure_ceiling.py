from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_amount
from lxml import etree
import json


class StrategicExpenditureCeiling(models.Model):
    _name = 'strategic.expenditure.ceiling'
    _description = 'Strategic Expenditure Ceiling'
    _inherit = ['mail.thread', 'auth.document.mixin']

    name = fields.Char(string="Reference", default=lambda self: _('New'),
                       copy=False, readonly=True)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string="Budget Year", required=True)
    segment1 = fields.Many2one(
        'account.analytic.account', string="Segment 1",
        domain="[('parent_id', '=', False), ('own_expenditure_ceilings', '=', True)]")
    ceiling_type = fields.Many2one(
        'budget.ceiling.type', string="Ceiling Type")

    # Derived type key, used to gate reserve / fetch behaviour.
    ceiling_type_option = fields.Selection(
        related='ceiling_type.type', string="Ceiling Type - Derived", store=True)
    is_capital = fields.Boolean(compute='_compute_type_flags', store=True)
    is_recurrent = fields.Boolean(compute='_compute_type_flags', store=True)
    is_cme = fields.Boolean(compute='_compute_type_flags', store=True)

    company_id = fields.Many2one(
        'res.company', string="Company",
        default=lambda self: self.env.company, required=True, readonly=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True)
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string="Status", default='draft', tracking=True)

    planned_amount_current = fields.Monetary(
        string="Planned Amount", currency_field='currency_id', readonly=True)
    planned_amount_plus1 = fields.Monetary(
        string="Projected Amount FY1", currency_field='currency_id', readonly=True)
    planned_amount_plus2 = fields.Monetary(
        string="Projected Amount FY2", currency_field='currency_id', readonly=True)

    reserve_amount_current = fields.Monetary(
        string="Reserve Amount", currency_field='currency_id')
    reserve_amount_plus1 = fields.Monetary(
        string="Reserve Amount FY1", currency_field='currency_id')
    reserve_amount_plus2 = fields.Monetary(
        string="Reserve Amount FY2", currency_field='currency_id')

    # [NEW] Minimum Local share (%) per year - Capital Expenditure only.
    # Local must be at least this % of the year's Planned / Projected Amount.
    local_percentage_current = fields.Float(
        string="Local %", digits=(5, 2), default=0.0)
    local_percentage_plus1 = fields.Float(
        string="Local % FY1", digits=(5, 2), default=0.0)
    local_percentage_plus2 = fields.Float(
        string="Local % FY2", digits=(5, 2), default=0.0)

    target_line_ids = fields.One2many(
        'strategic.expenditure.ceiling.line', 'target_id',
        string="Expenditure Ceiling")
    target_groups_json = fields.Char(
        compute='_compute_target_groups_json', store=False)

    # Header total variance = planned - reserve - proposed (per year).
    variance_current = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_total_variance', store=True, readonly=True)
    variance_plus1 = fields.Monetary(
        string="Variance FY1", currency_field='currency_id',
        compute='_compute_total_variance', store=True, readonly=True)
    variance_plus2 = fields.Monetary(
        string="Variance FY2", currency_field='currency_id',
        compute='_compute_total_variance', store=True, readonly=True)

    planned_amount_current_label = fields.Char(compute='_compute_amount_labels')
    planned_amount_plus1_label = fields.Char(compute='_compute_amount_labels')
    planned_amount_plus2_label = fields.Char(compute='_compute_amount_labels')
    reserve_amount_current_label = fields.Char(compute='_compute_amount_labels')
    reserve_amount_plus1_label = fields.Char(compute='_compute_amount_labels')
    reserve_amount_plus2_label = fields.Char(compute='_compute_amount_labels')
    variance_current_label = fields.Char(compute='_compute_amount_labels')
    variance_plus1_label = fields.Char(compute='_compute_amount_labels')
    variance_plus2_label = fields.Char(compute='_compute_amount_labels')
    # [NEW]
    local_percentage_current_label = fields.Char(compute='_compute_amount_labels')
    local_percentage_plus1_label = fields.Char(compute='_compute_amount_labels')
    local_percentage_plus2_label = fields.Char(compute='_compute_amount_labels')
    gvt_priority_amount_current = fields.Monetary(
        string="Govt Priority Projects", currency_field='currency_id')
    gvt_priority_amount_plus1 = fields.Monetary(
        string="Govt Priority Projects FY1", currency_field='currency_id')
    gvt_priority_amount_plus2 = fields.Monetary(
        string="Govt Priority Projects FY2", currency_field='currency_id')

    gvt_priority_amount_current_label = fields.Char(compute='_compute_amount_labels')
    gvt_priority_amount_plus1_label = fields.Char(compute='_compute_amount_labels')
    gvt_priority_amount_plus2_label = fields.Char(compute='_compute_amount_labels')  


    sc_move_id = fields.Many2one('account.move', string='Reserve Journal Entry',
                                 readonly=True, copy=False)
    gvt_move_id = fields.Many2one('account.move', string='Govt Priority Journal Entry',
                                  readonly=True, copy=False)

    hide_central = fields.Boolean(compute='_compute_hide_layer_fields')
    hide_local = fields.Boolean(compute='_compute_hide_layer_fields')
    active = fields.Boolean(string="Active", default=True, tracking=True)

    _REVISION_COPY_KEYS = (
        'x_revision_number', 'x_unrevisioned_name',
        'x_current_revision_id', 'x_old_revision_ids',
    )

    def copy(self, default=None):
        default = dict(default or {})
        if any(key in default for key in self._REVISION_COPY_KEYS) \
                or self.env.context.get('skip_year_unique_check'):
            self = self.with_context(year_unique_exclude_ids=self.ids)
        return super().copy(default)

    def _get_year_duplicate(self, exclude_ids=None):
        """Another ACTIVE revenue target for the same year + organization."""
        self.ensure_one()
        if not self.fiscal_year_id or not self.segment1 or not self.active:
            return self.browse()
        return self.search([
            ('id', 'not in', ([self._origin.id] if self._origin.id else []) + (exclude_ids or [])),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('segment1', '=', self.segment1.id),
            ('company_id', '=', self.company_id.id),
        ], limit=1)

    @api.constrains('fiscal_year_id', 'segment1', 'company_id', 'active')
    def _check_unique_year_organization(self):
        exclude_ids = self.env.context.get('year_unique_exclude_ids') or []
        for rec in self:
            duplicate = rec._get_year_duplicate(exclude_ids)
            if duplicate:
                raise ValidationError(_(
                    "An Expenditure Ceiling (%(name)s) already exists for "
                    "organization %(org)s and budget year %(year)s.",
                    name=duplicate.name,
                    org=rec.segment1.display_name,
                    year=rec.fiscal_year_id.display_name,
                ))

    @api.onchange('fiscal_year_id', 'segment1')
    def _onchange_year_organization_unique(self):
        for rec in self:
            duplicate = rec._get_year_duplicate()
            if duplicate:
                raise ValidationError(_(
                    "An Expenditure Ceiling (%(name)s) already exists for "
                    "organization %(org)s and budget year %(year)s.",
                    name=duplicate.name,
                    org=rec.segment1.display_name,
                    year=rec.fiscal_year_id.display_name,
                ))

    # @api.depends(
    # 'ceiling_type_option',
    # 'segment1.tier_type_id.layer',
    # 'segment1.revenue_tier_type_id.layer',
    # )
    # def _compute_hide_layer_fields(self):
    #     recurrent_types = (
    #         'recurrent_expenditure',
    #         'centrally_managed_expenses',
    #         'technical_expenditure',
    #     )
    #     for rec in self:
    #         rec.hide_central = False
    #         rec.hide_local = False
    #         ctype = rec.ceiling_type_option
    #         seg1 = rec.segment1
    #         if not ctype or not seg1 or ctype == 'capital_expenditure':
    #             continue
    #         if ctype in recurrent_types:
    #             layer = seg1.tier_type_id.layer
    #         else:
    #             layer = seg1.revenue_tier_type_id.layer
    #         if layer == 'central':
    #             rec.hide_local = True
    #         elif layer == 'local':
    #             rec.hide_central = True

    @api.depends('segment1.is_targeting_central', 'segment1.is_targeting_local')
    def _compute_hide_layer_fields(self):
        for rec in self:
            seg1 = rec.segment1
            central = seg1.is_targeting_central
            local = seg1.is_targeting_local
            # both (or neither) -> show both; otherwise show only the one ticked
            rec.hide_central = bool(local and not central)
            rec.hide_local = bool(central and not local)

    # fund_type -> (amount field on this model, guard move field, label)
    _JE_SECTIONS = {
        'reserve': ('reserve_amount_current', 'sc_move_id', 'Strategic Ceiling Reserve'),
        'govt_priority': ('gvt_priority_amount_current', 'gvt_move_id', 'Strategic Ceiling Govt Priority'),
    }

    def _post_section_journal_entries(self):
        Move = self.env['account.move'].sudo()
        Config = self.env['budget.account.config'].sudo()
        for rec in self:
            for fund_type, (amount_field, move_field, label_prefix) in rec._JE_SECTIONS.items():
                if rec[move_field]:                      # already posted
                    continue
                amount = rec[amount_field] or 0.0
                if not amount:                           # nothing to post -> skip
                    continue
                # Capital Expenditure ceilings post their reserve to the
                # 'capital_reserve' config, so capital reserves are kept in a
                # separate account from the generic (recurrent) reserve.
                config_fund_type = fund_type
                if fund_type == 'reserve' and rec.is_capital:
                    config_fund_type = 'capital_reserve'
                line = Config._get_config_line(
                    rec.fiscal_year_id, config_fund_type, rec.company_id)
                if line and not line.post_entry:         # section disabled -> skip
                    continue
                if not line:
                    raise ValidationError(_(
                        "%(label)s account configuration is not set for budget year "
                        "'%(fy)s'. Configure it under Budget > Configuration > "
                        "Budget Account Configuration before approving."
                    ) % {'label': label_prefix, 'fy': rec.fiscal_year_id.display_name or ''})
                missing = []
                if not line.journal_id:
                    missing.append(_("Journal"))
                if not line.debit_account_id:
                    missing.append(_("Debit Account"))
                if not line.credit_account_id:
                    missing.append(_("Credit Account"))
                if missing:
                    raise ValidationError(_(
                        "%(label)s journal configuration is incomplete for budget "
                        "year '%(fy)s'. Missing: %(fields)s."
                    ) % {'label': label_prefix, 'fy': rec.fiscal_year_id.display_name or '',
                         'fields': ", ".join(missing)})
                je_label = "%s %s" % (label_prefix, rec.display_name or '')
                move = Move.create({
                    'move_type': 'entry',
                    'journal_id': line.journal_id.id,
                    'date': fields.Date.context_today(rec),
                    'ref': je_label,
                    'segment1': rec.segment1.id or False,
                    'segment2': line.segment2.id or False,
                    'line_ids': [
                        (0, 0, {'name': je_label, 'account_id': line.debit_account_id.id,
                                'debit': amount, 'credit': 0.0}),
                        (0, 0, {'name': je_label, 'account_id': line.credit_account_id.id,
                                'debit': 0.0, 'credit': amount}),
                    ],
                })
                move.action_post()
                rec[move_field] = move.id
        return True

    # def write(self, vals):
    #     res = super().write(vals)
    #     if vals.get('state') == 'approved':
    #         self._validate_reserve_je_config()
    #         self._create_reserve_journal_entry()
    #     return res  

    _YEAR_KEYS = (('current', ''), ('plus1', '_plus1'), ('plus2', '_plus2'))

    def _proposed_for_year(self, key):
        """Proposed = Planned - Reserve - Govt Priority Projects."""
        self.ensure_one()
        return ((self[f'planned_amount_{key}'] or 0.0)
                - (self[f'reserve_amount_{key}'] or 0.0)
                - (self[f'gvt_priority_amount_{key}'] or 0.0))

    @api.onchange(
        'gvt_priority_amount_current',
        'gvt_priority_amount_plus1',
        'gvt_priority_amount_plus2',
    )
    def _onchange_gvt_priority_amount(self):
        for rec in self:
            if not rec.is_capital:
                continue
            for line in rec.target_line_ids:
                if rec.gvt_priority_amount_current != rec._origin.gvt_priority_amount_current:
                    line.proposed_amount = (rec.planned_amount_current
                                            - rec.reserve_amount_current
                                            - rec.gvt_priority_amount_current)
                    line.current_central_amt = 0.0
                    line.current_local_amt = 0.0
                if rec.gvt_priority_amount_plus1 != rec._origin.gvt_priority_amount_plus1:
                    line.proposed_amount_plus1 = (rec.planned_amount_plus1
                                                  - rec.reserve_amount_plus1
                                                  - rec.gvt_priority_amount_plus1)
                    line.current_central_amt_plus1 = 0.0
                    line.current_local_amt_plus1 = 0.0
                if rec.gvt_priority_amount_plus2 != rec._origin.gvt_priority_amount_plus2:
                    line.proposed_amount_plus2 = (rec.planned_amount_plus2
                                                  - rec.reserve_amount_plus2
                                                  - rec.gvt_priority_amount_plus2)
                    line.current_central_amt_plus2 = 0.0
                    line.current_local_amt_plus2 = 0.0

    @api.depends('ceiling_type_option')
    def _compute_type_flags(self):
        for rec in self:
            opt = rec.ceiling_type_option
            rec.is_capital = opt == 'capital_expenditure'
            rec.is_recurrent = opt == 'recurrent_expenditure'
            rec.is_cme = opt == 'centrally_managed_expenses'

    @api.depends('fiscal_year_id')
    def _compute_amount_labels(self):
        for rec in self:
            if rec.fiscal_year_id and rec.fiscal_year_id.date_from:
                year = rec.fiscal_year_id.date_from.year
                rec.planned_amount_current_label = f"{year} - Planned Amount"
                rec.planned_amount_plus1_label = f"{year + 1} - Projected Amount"
                rec.planned_amount_plus2_label = f"{year + 2} - Projected Amount"
                rec.reserve_amount_current_label = f"{year} - Reserve Amount"
                rec.reserve_amount_plus1_label = f"{year + 1} - Reserve Amount"
                rec.reserve_amount_plus2_label = f"{year + 2} - Reserve Amount"
                rec.variance_current_label = f"{year} - Variance"
                rec.variance_plus1_label = f"{year + 1} - Variance"
                rec.variance_plus2_label = f"{year + 2} - Variance"
                rec.local_percentage_current_label = f"{year} - Minimum Local %"
                rec.local_percentage_plus1_label = f"{year + 1} - Minimum Local %"
                rec.local_percentage_plus2_label = f"{year + 2} - Minimum Local %"
                rec.gvt_priority_amount_current_label = f"{year} - Govt Priority Projects"
                rec.gvt_priority_amount_plus1_label = f"{year + 1} - Govt Priority Projects"
                rec.gvt_priority_amount_plus2_label = f"{year + 2} - Govt Priority Projects"
            else:
                rec.planned_amount_current_label = "Planned Amount"
                rec.planned_amount_plus1_label = "Projected Amount"
                rec.planned_amount_plus2_label = "Projected Amount"
                rec.reserve_amount_current_label = "Reserve Amount"
                rec.reserve_amount_plus1_label = "Reserve Amount"
                rec.reserve_amount_plus2_label = "Reserve Amount"
                rec.variance_current_label = "Variance"
                rec.variance_plus1_label = "Variance"
                rec.variance_plus2_label = "Variance"
                rec.local_percentage_current_label = "Minimum Local %"
                rec.local_percentage_plus1_label = "Minimum Local %"
                rec.local_percentage_plus2_label = "Minimum Local %"
                rec.gvt_priority_amount_current_label = "Govt Priority Projects"
                rec.gvt_priority_amount_plus1_label = "Govt Priority Projects"
                rec.gvt_priority_amount_plus2_label = "Govt Priority Projects"

    @api.depends(
        'planned_amount_current', 'planned_amount_plus1', 'planned_amount_plus2',
        'reserve_amount_current', 'reserve_amount_plus1', 'reserve_amount_plus2',
        'target_line_ids.proposed_amount',
        'target_line_ids.proposed_amount_plus1',
        'target_line_ids.proposed_amount_plus2',
    )
    def _compute_total_variance(self):
        for rec in self:
            proposed_cur = sum(rec.target_line_ids.mapped('proposed_amount'))
            proposed_p1 = sum(rec.target_line_ids.mapped('proposed_amount_plus1'))
            proposed_p2 = sum(rec.target_line_ids.mapped('proposed_amount_plus2'))
            rec.variance_current = (rec.planned_amount_current or 0.0) - (
                rec.reserve_amount_current or 0.0) - proposed_cur
            rec.variance_plus1 = (rec.planned_amount_plus1 or 0.0) - (
                rec.reserve_amount_plus1 or 0.0) - proposed_p1
            rec.variance_plus2 = (rec.planned_amount_plus2 or 0.0) - (
                rec.reserve_amount_plus2 or 0.0) - proposed_p2

    @api.depends('fiscal_year_id')
    def _compute_target_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                year = fy.date_from.year if fy.date_from else (
                    fy.date_to.year if fy.date_to else None)
            if year:
                label_cur = str(year)
                label_p1 = str(year + 1)
                label_p2 = str(year + 2)
            else:
                label_cur, label_p1, label_p2 = _("Current"), _("+1"), _("+2")
            rec.target_groups_json = json.dumps([
                {
                    "label": label_cur,
                    "columns": [
                        "proposed_amount",
                        "current_central_amt",
                        "current_local_amt",
                        "variance_fy",
                    ],
                },
                {
                    "label": label_p1,
                    "columns": [
                        "proposed_amount_plus1",
                        "current_central_amt_plus1",
                        "current_local_amt_plus1",
                        "variance_fy1",
                    ],
                },
                {
                    "label": label_p2,
                    "columns": [
                        "proposed_amount_plus2",
                        "current_central_amt_plus2",
                        "current_local_amt_plus2",
                        "variance_fy2",
                    ],
                },
            ])

    @api.onchange(
        'reserve_amount_current',
        'reserve_amount_plus1',
        'reserve_amount_plus2',
    )
    def _onchange_reserve_amount(self):
        for rec in self:
            for line in rec.target_line_ids:
                if rec.reserve_amount_current != rec._origin.reserve_amount_current:
                    line.proposed_amount = rec.planned_amount_current - rec.reserve_amount_current
                    line.current_central_amt = 0.0
                    line.current_local_amt = 0.0
                if rec.reserve_amount_plus1 != rec._origin.reserve_amount_plus1:
                    line.proposed_amount_plus1 = rec.planned_amount_plus1 - rec.reserve_amount_plus1
                    line.current_central_amt_plus1 = 0.0
                    line.current_local_amt_plus1 = 0.0
                if rec.reserve_amount_plus2 != rec._origin.reserve_amount_plus2:
                    line.proposed_amount_plus2 = rec.planned_amount_plus2 - rec.reserve_amount_plus2
                    line.current_central_amt_plus2 = 0.0
                    line.current_local_amt_plus2 = 0.0

    # ------------------------------------------------------------------
    # [NEW] Percentage for distribution (Capital Expenditure only)
    # ------------------------------------------------------------------
    @api.onchange('ceiling_type')
    def _onchange_ceiling_type_percentage(self):
        """Distribution % applies only to Capital Expenditure."""
        for rec in self:
            if not rec.is_capital:
                rec.local_percentage_current = 0.0
                rec.local_percentage_plus1 = 0.0
                rec.local_percentage_plus2 = 0.0
                rec.gvt_priority_amount_current = 0.0
                rec.gvt_priority_amount_plus1 = 0.0
                rec.gvt_priority_amount_plus2 = 0.0

    @api.constrains(
        'local_percentage_current',
        'local_percentage_plus1',
        'local_percentage_plus2',
    )
    def _check_local_percentage(self):
        for rec in self:
            for fname in ('local_percentage_current',
                          'local_percentage_plus1',
                          'local_percentage_plus2'):
                if not 0.0 <= (rec[fname] or 0.0) <= 100.0:
                    raise ValidationError(_(
                        "%s must be between 0 and 100.")
                        % rec[f"{fname}_label"])
            # % changed after Local / Central were entered -> re-check every line
            rec.target_line_ids._check_local_minimum()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'strategic.expenditure.ceiling') or _('New')
        records = super().create(vals_list)
        records._check_lines_local_required()
        return records

    def _check_lines_local_required(self):
        """On save: re-check the Minimum Local % / maximum Central rules on
        every line (Capital only). Local = 0 is allowed (not entered yet)."""
        if self.env.context.get('skip_local_check'):
            return
        for rec in self.filtered('is_capital'):
            rec.target_line_ids._check_local_minimum()

    # ------------------------------------------------------------------
    # Generic fetch dispatcher
    # ------------------------------------------------------------------
    def action_fetch_from_strategic_expenditure(self):
        self.ensure_one()
        if not self.ceiling_type:
            raise UserError(_("Please select a Ceiling Type before fetching."))
        if not self.segment1:
            raise UserError(_("Please select an Organization before fetching."))

        # [NEW] fetch resets Local / Central to 0 -> user fills them afterwards
        self = self.with_context(skip_local_check=True)
        opt = self.ceiling_type_option
        if opt == 'capital_expenditure':
            return self._fetch_capital_or_cme(use_reserve=True)
        if opt == 'centrally_managed_expenses':
            return self._fetch_capital_or_cme(use_reserve=False)
        if opt == 'recurrent_expenditure':
            return self._fetch_recurrent_from_l2()
        raise UserError(_(
            "Fetch is only supported for Capital Expenditure, "
            "Recurrent Expenditure, and Centrally Managed Expenses."))

    def _get_strategic_expenditure_line(self):
        """The matching expenditure line on the Strategic Ceiling for this type."""
        ceiling = self.env['budget.strategic.ceiling'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ], limit=1)
        if not ceiling:
            raise UserError(_(
                "No Strategic Ceiling found for the selected Budget Year."))
        line = ceiling.strategic_ceiling_expenditure_ids.filtered(
            lambda l: l.budget_ceiling_type_id
            and l.budget_ceiling_type_id.type == self.ceiling_type_option)
        if not line:
            raise UserError(_(
                "No %s expenditure line found for the selected Budget Year."
            ) % self.ceiling_type.name)
        return line[0]

    def _fetch_capital_or_cme(self, use_reserve):
        """Capital = planned - reserve. CME = planned (reserve forced to 0)."""
        exp = self._get_strategic_expenditure_line()
        self.planned_amount_current = exp.planned_amount
        self.planned_amount_plus1 = exp.plus_1_projected_amount
        self.planned_amount_plus2 = exp.plus_2_projected_amount
        if not use_reserve:
            self.reserve_amount_current = 0.0
            self.reserve_amount_plus1 = 0.0
            self.reserve_amount_plus2 = 0.0
        if self.is_capital:
            gvt_cur = self.gvt_priority_amount_current or 0.0
            gvt_p1 = self.gvt_priority_amount_plus1 or 0.0
            gvt_p2 = self.gvt_priority_amount_plus2 or 0.0
        else:
            gvt_cur = gvt_p1 = gvt_p2 = 0.0

        vals = {
            'segment1': self.segment1.id,
            'proposed_amount':
                self.planned_amount_current - self.reserve_amount_current - gvt_cur,
            'proposed_amount_plus1':
                self.planned_amount_plus1 - self.reserve_amount_plus1 - gvt_p1,
            'proposed_amount_plus2':
                self.planned_amount_plus2 - self.reserve_amount_plus2 - gvt_p2,
            # planned changed -> old Central/Local values are no longer valid
            'current_central_amt': 0.0,
            'current_local_amt': 0.0,
            'current_central_amt_plus1': 0.0,
            'current_local_amt_plus1': 0.0,
            'current_central_amt_plus2': 0.0,
            'current_local_amt_plus2': 0.0,
        }
        if self.ceiling_type_option == 'centrally_managed_expenses':
            vals['current_central_amt'] = vals['proposed_amount']
            vals['current_central_amt_plus1'] = vals['proposed_amount_plus1']
            vals['current_central_amt_plus2'] = vals['proposed_amount_plus2']
        existing_line = self.target_line_ids[:1]
        if existing_line:
            existing_line.write(vals)
            (self.target_line_ids - existing_line).unlink()
        else:
            vals['target_id'] = self.id
            self.env['strategic.expenditure.ceiling.line'].create(vals)
        return True

    def _fetch_recurrent_from_l2(self):
        exp = self._get_strategic_expenditure_line()

        l2 = exp.recurrent_l2_id
        if not l2:
            raise UserError(_(
                "No Recurrent L2 found on the Strategic Ceiling expenditure "
                "line. Open the Recurrent line's L2 and enter the breakdown "
                "first."))

        current_line = l2.l2_line_ids.filtered(
            lambda l: l.segment1 == self.segment1)
        plus1_line = l2.l2_line_plus1_ids.filtered(
            lambda l: l.segment1 == self.segment1)
        plus2_line = l2.l2_line_plus2_ids.filtered(
            lambda l: l.segment1 == self.segment1)

        if not (current_line or plus1_line or plus2_line):
            raise UserError(_(
                "No matching Recurrent L2 lines found for Organization '%s'."
            ) % self.segment1.display_name)

        prop_cur = sum(current_line.mapped('proposed_amount'))
        prop_p1 = sum(plus1_line.mapped('proposed_amount'))
        prop_p2 = sum(plus2_line.mapped('proposed_amount'))

        self.planned_amount_current = prop_cur
        self.planned_amount_plus1 = prop_p1
        self.planned_amount_plus2 = prop_p2

        vals = {
            'segment1': self.segment1.id,
            'proposed_amount': prop_cur - (self.reserve_amount_current or 0.0),
            'proposed_amount_plus1': prop_p1 - (self.reserve_amount_plus1 or 0.0),
            'proposed_amount_plus2': prop_p2 - (self.reserve_amount_plus2 or 0.0),
            'current_central_amt': 0.0,
            'current_local_amt': 0.0,
            'current_central_amt_plus1': 0.0,
            'current_local_amt_plus1': 0.0,
            'current_central_amt_plus2': 0.0,
            'current_local_amt_plus2': 0.0,
        }

        existing_line = self.target_line_ids[:1]
        if existing_line:
            existing_line.write(vals)
            (self.target_line_ids - existing_line).unlink()
        else:
            vals['target_id'] = self.id
            self.env['strategic.expenditure.ceiling.line'].create(vals)
        return True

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
                    [('segments', '=', field_name)], limit=1)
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
                    user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                restrict = f"('id', 'child_of', {allowed_ids})," if allowed_ids else ""
                domain = (
                    f"[{restrict}"
                    f"('plan_id', '=', {plan.id}),"       # ← plan is already in the domain
                    f"('block_entries', '=', False),"
                    f"('own_expenditure_ceilings', '=', True)]"
                )
                node.set("domain", domain)

                node.set("domain", domain)
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    def write(self, vals):
        res = super().write(vals)
        reserve_keys = {'reserve_amount_current', 'reserve_amount_plus1', 'reserve_amount_plus2'}
        # [NEW] lines saved in the same call (from the form) already hold the
        # values the user re-entered after the reserve onchange -> keep them
        if reserve_keys & set(vals) and 'target_line_ids' not in vals:
            for rec in self:
                for line in rec.target_line_ids:
                    line.proposed_amount = (rec.planned_amount_current or 0.0) - (rec.reserve_amount_current or 0.0)
                    line.proposed_amount_plus1 = (rec.planned_amount_plus1 or 0.0) - (rec.reserve_amount_plus1 or 0.0)
                    line.proposed_amount_plus2 = (rec.planned_amount_plus2 or 0.0) - (rec.reserve_amount_plus2 or 0.0)
                    if 'reserve_amount_current' in vals:
                        line.current_central_amt = 0.0
                        line.current_local_amt = 0.0
                    if 'reserve_amount_plus1' in vals:
                        line.current_central_amt_plus1 = 0.0
                        line.current_local_amt_plus1 = 0.0
                    if 'reserve_amount_plus2' in vals:
                        line.current_central_amt_plus2 = 0.0
                        line.current_local_amt_plus2 = 0.0
        gvt_keys = {'gvt_priority_amount_current', 'gvt_priority_amount_plus1',
                    'gvt_priority_amount_plus2'}
        if gvt_keys & set(vals) and 'target_line_ids' not in vals:
            for rec in self.filtered('is_capital'):
                line_vals = {}
                if 'gvt_priority_amount_current' in vals:
                    line_vals.update({
                        'proposed_amount': (rec.planned_amount_current or 0.0)
                        - (rec.reserve_amount_current or 0.0)
                        - (rec.gvt_priority_amount_current or 0.0),
                        'current_central_amt': 0.0,
                        'current_local_amt': 0.0,
                    })
                if 'gvt_priority_amount_plus1' in vals:
                    line_vals.update({
                        'proposed_amount_plus1': (rec.planned_amount_plus1 or 0.0)
                        - (rec.reserve_amount_plus1 or 0.0)
                        - (rec.gvt_priority_amount_plus1 or 0.0),
                        'current_central_amt_plus1': 0.0,
                        'current_local_amt_plus1': 0.0,
                    })
                if 'gvt_priority_amount_plus2' in vals:
                    line_vals.update({
                        'proposed_amount_plus2': (rec.planned_amount_plus2 or 0.0)
                        - (rec.reserve_amount_plus2 or 0.0)
                        - (rec.gvt_priority_amount_plus2 or 0.0),
                        'current_central_amt_plus2': 0.0,
                        'current_local_amt_plus2': 0.0,
                    })
                if line_vals and rec.target_line_ids:
                    rec.target_line_ids.write(line_vals)                 
        self._check_lines_local_required()
        if vals.get('state') == 'approved':
            # self._validate_reserve_je_config()
            self._post_section_journal_entries()
        return res


class StrategicExpenditureCeilingLine(models.Model):
    _name = 'strategic.expenditure.ceiling.line'
    _description = 'Strategic Expenditure Ceiling Line'

    target_id = fields.Many2one(
        'strategic.expenditure.ceiling', string="Expenditure Ceiling",
        ondelete='cascade')
    company_id = fields.Many2one(
        'res.company', related='target_id.company_id', store=True, readonly=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True)
    segment1 = fields.Many2one(
        'account.analytic.account', string="Segment 1",
        domain="[('parent_id', '=', False)]")
    # [NEW]
    is_capital = fields.Boolean(related='target_id.is_capital')

    proposed_amount = fields.Monetary(string="Proposed Amount")
    current_central_amt = fields.Monetary(string="Central")
    current_local_amt = fields.Monetary(string="Local")
    proposed_amount_plus1 = fields.Monetary(string="Proposed Amount Fy1")
    current_central_amt_plus1 = fields.Monetary(string="Central FY1")
    current_local_amt_plus1 = fields.Monetary(string="Local FY1")
    proposed_amount_plus2 = fields.Monetary(string="Proposed Amount FY2")
    current_central_amt_plus2 = fields.Monetary(string="Central FY2")
    current_local_amt_plus2 = fields.Monetary(string="Local FY2")

    # Line variance = proposed - (central + local), per year.
    variance_fy = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_line_variance', store=True, readonly=True)
    variance_fy1 = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_line_variance', store=True, readonly=True)
    variance_fy2 = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_line_variance', store=True, readonly=True)

    @api.depends(
        'proposed_amount', 'current_central_amt', 'current_local_amt',
        'proposed_amount_plus1', 'current_central_amt_plus1', 'current_local_amt_plus1',
        'proposed_amount_plus2', 'current_central_amt_plus2', 'current_local_amt_plus2',
    )
    def _compute_line_variance(self):
        for line in self:
            line.variance_fy = (line.proposed_amount or 0.0) - (
                (line.current_central_amt or 0.0) + (line.current_local_amt or 0.0))
            line.variance_fy1 = (line.proposed_amount_plus1 or 0.0) - (
                (line.current_central_amt_plus1 or 0.0) + (line.current_local_amt_plus1 or 0.0))
            line.variance_fy2 = (line.proposed_amount_plus2 or 0.0) - (
                (line.current_central_amt_plus2 or 0.0) + (line.current_local_amt_plus2 or 0.0))

    @api.constrains(
        'proposed_amount',
        'current_central_amt',
        'current_local_amt',
        'proposed_amount_plus1',
        'current_central_amt_plus1',
        'current_local_amt_plus1',
        'proposed_amount_plus2',
        'current_central_amt_plus2',
        'current_local_amt_plus2',
    )
    def _check_amount_split(self):
        for line in self:
            if line.current_central_amt + line.current_local_amt > line.proposed_amount:
                raise ValidationError(_(
                    "Central + Local amount cannot exceed the Proposed Amount "
                    "for the current year."))
            if line.current_central_amt_plus1 + line.current_local_amt_plus1 > line.proposed_amount_plus1:
                raise ValidationError(_(
                    "Central + Local amount cannot exceed the Proposed Amount "
                    "for Plus 1 year."))
            if line.current_central_amt_plus2 + line.current_local_amt_plus2 > line.proposed_amount_plus2:
                raise ValidationError(_(
                    "Central + Local amount cannot exceed the Proposed Amount "
                    "for Plus 2 year."))


    _LOCAL_MAP = {
        '': ('local_percentage_current',),
        '_plus1': ('local_percentage_plus1',),
        '_plus2': ('local_percentage_plus2',),
    }

    def _get_local_min_info(self, suffix):
        self.ensure_one()
        pct_field = self._LOCAL_MAP[suffix][0]
        header = self.target_id
        pct = (header[pct_field] or 0.0) if header.is_capital else 0.0
        base = self[f'proposed_amount{suffix}'] or 0.0
        currency = self.currency_id or self.env.company.currency_id
        min_local = currency.round(base * pct / 100.0)
        return pct, min_local, base

    def _validate_local_minimum(self, suffix):  
        self.ensure_one()
        pct, min_local, base = self._get_local_min_info(suffix)
        if not pct or not min_local:
            return
        local = self[f'current_local_amt{suffix}'] or 0.0
        if not local:
            return
        currency = self.currency_id or self.env.company.currency_id
        if currency.compare_amounts(local, min_local) < 0:
            raise ValidationError(_(
                "Local Amount cannot be less than %(min_local)s "
                "(%(pct)s%% of the Proposed Amount).",
                min_local=format_amount(self.env, min_local, currency),
                pct=f"{pct:g}",
            ))

    def _validate_central_maximum(self, suffix):
        self.ensure_one()
        pct, min_local, base = self._get_local_min_info(suffix)
        if not pct or not base:
            return
        currency = self.currency_id or self.env.company.currency_id
        max_central = currency.round(base - min_local)
        central = self[f'current_central_amt{suffix}'] or 0.0
        if currency.compare_amounts(central, max_central) > 0:
            raise ValidationError(_(
                "Central Amount cannot be greater than %(max_central)s. "
                "With a Minimum Local of %(pct)s%% of the Proposed Amount",
                max_central=format_amount(self.env, max_central, currency),
                pct=f"{pct:g}",
                central_pct=f"{100 - pct:g}",
            ))

    @api.onchange('current_local_amt', 'current_central_amt')
    def _onchange_local_current(self):
        self._validate_local_minimum('')
        self._validate_central_maximum('')

    @api.onchange('current_local_amt_plus1', 'current_central_amt_plus1')
    def _onchange_local_plus1(self):
        self._validate_local_minimum('_plus1')
        self._validate_central_maximum('_plus1')

    @api.onchange('current_local_amt_plus2', 'current_central_amt_plus2')
    def _onchange_local_plus2(self):
        self._validate_local_minimum('_plus2')
        self._validate_central_maximum('_plus2')

    @api.constrains(
        'current_local_amt', 'current_local_amt_plus1', 'current_local_amt_plus2',
        'current_central_amt', 'current_central_amt_plus1', 'current_central_amt_plus2')
    def _check_local_minimum(self):
        """Server-side guard (save / import / RPC).
        Local = 0 is allowed (treated as not entered); a Local that IS entered
        must still meet the Minimum Local %, and Central must not exceed the
        share left after the Minimum Local %."""
        if self.env.context.get('skip_local_check'):
            return
        for line in self:
            for suffix in ('', '_plus1', '_plus2'):
                line._validate_local_minimum(suffix)
                line._validate_central_maximum(suffix)