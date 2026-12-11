from odoo import models, fields,api,_
import json
from lxml import etree
import json
import io
import base64
import pandas as pd
import re
from odoo.exceptions import ValidationError, UserError
import logging
_logger = logging.getLogger(__name__)
from odoo.tools import float_round


class BudgetStrategicCeiling(models.Model):
    _name = 'budget.strategic.ceiling'
    _description = 'Budget Strategic Ceiling'
    _inherit = ['mail.thread','auth.document.mixin','statusbar.time.mixin']
    

    seq = fields.Integer(string="Sequence")
    name = fields.Char(string="Name")
    fiscal_year_id=fields.Many2one('account.fiscal.year',string="Budget Year",required=True)
    company_id = fields.Many2one(
	    'res.company',
	    string="Company",
	    default=lambda self: self.env.company
	)

    sc_move_id = fields.Many2one('account.move', string='Reserve Journal Entry',readonly=True, copy=False)

    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    strategic_ceiling_line_ids = fields.One2many(
        'budget.strategic.ceiling.line',
        'strategic_ceiling_id',
        string="Strategic Ceiling Lines"
    )
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    budget_type_id=fields.Many2one('budget.type',string="Budget Type")
    strategic_ceiling_revenue_ids=fields.One2many('budget.strategic.ceiling.line.revenue', 'strategic_ceiling_revenue_id', string="Strategic Revenue")
    strategic_ceiling_expenditure_ids=fields.One2many('budget.strategic.ceiling.line.expenditure', 'strategic_ceiling_expenditure_id', string="Strategic Expenditure")

    total_expenditure_fy = fields.Monetary(string="Total Expenditure", currency_field='currency_id', readonly=True)
    total_expenditure_fy1 = fields.Monetary(string="Total Expenditure FY1", currency_field='currency_id', readonly=True)
    total_expenditure_fy2 = fields.Monetary(string="Total Expenditure FY2", currency_field='currency_id', readonly=True)
    total_expenditure_fy_label = fields.Char(string="Total Expenditure FY Label", compute="_compute_expenditure_fy_labels", help="{Expenditure Total} = {Net Resource Envelope (after planning adjustments)}")
    total_expenditure_fy1_label = fields.Char(string="Total Expenditure FY+1 Label", compute="_compute_expenditure_fy_labels", help="{Expenditure Total} = {Net Resource Envelope (after planning adjustments)}")
    total_expenditure_fy2_label = fields.Char(string="Total Expenditure FY+2 Label", compute="_compute_expenditure_fy_labels", help="{Expenditure Total} = {Net Resource Envelope (after planning adjustments)}")

    reserve_fy = fields.Monetary(string="Reserve", currency_field='currency_id')
    reserve_fy1 = fields.Monetary(string="Reserve FY1", currency_field='currency_id')
    reserve_fy2 = fields.Monetary(string="Reserve FY2", currency_field='currency_id')   
    reserve_fy_label = fields.Char(string="Reserve FY Label", compute="_compute_expenditure_fy_labels", help="{Reserve Amount} = Portion of funds kept aside for future or unexpected use")
    reserve_fy1_label = fields.Char(string="Reserve FY+1 Label", compute="_compute_expenditure_fy_labels", help="{Reserve Amount} = Portion of funds kept aside for future or unexpected use")
    reserve_fy2_label = fields.Char(string="Reserve FY+2 Label", compute="_compute_expenditure_fy_labels", help="{Reserve Amount} = Portion of funds kept aside for future or unexpected use")

    available_amount_fy = fields.Monetary(string="Available Amount", currency_field='currency_id', compute="_compute_available_amount", store=True ,readonly=True,help="Ceiling Amount = Expenditure Total - Reserve Amount")
    available_amount_fy1 = fields.Monetary(string="Available Amount", currency_field='currency_id', compute="_compute_available_amount", store=True ,readonly=True,help="Ceiling Amount = Expenditure Total - Reserve Amount")
    available_amount_fy2 = fields.Monetary(string="Available Amount", currency_field='currency_id', compute="_compute_available_amount", store=True ,readonly=True,help="Ceiling Amount = Expenditure Total - Reserve Amount")
    available_amount_fy_label = fields.Char(string="Available Amount FY Label", compute="_compute_expenditure_fy_labels", help="{Ceiling Amount} = {Expenditure Total} - {Reserve Amount}")
    available_amount_fy1_label = fields.Char(string="Available Amount FY+1 Label", compute="_compute_expenditure_fy_labels", help="{Ceiling Amount} = {Expenditure Total} - {Reserve Amount}")
    available_amount_fy2_label = fields.Char(string="Available Amount FY+2 Label", compute="_compute_expenditure_fy_labels", help="{Ceiling Amount} = {Expenditure Total} - {Reserve Amount}")

    variance_available_fy = fields.Monetary(
        string="Variance",
        currency_field='currency_id',
        compute='_compute_available_variance',
        store=True,
        readonly=True,
        help="Variance = Ceiling Amount - Total Planned Expenditure"
    )
    variance_available_fy1 = fields.Monetary(
        string="Variance",
        currency_field='currency_id',
        compute='_compute_available_variance',
        store=True,
        readonly=True,
        help="Variance = Ceiling Amount - Total Planned Expenditure"
    )
    variance_available_fy2 = fields.Monetary(
        string="Variance",
        currency_field='currency_id',
        compute='_compute_available_variance',
        store=True,
        readonly=True,
        help="Variance = Ceiling Amount - Total Planned Expenditure"
    )

    deviation_limit_fy = fields.Float(
        string="Deviation Limit (%)",
        compute='_compute_deviation_limit',
        store=True,
        readonly=True,
        digits=(5, 2),
        help="Deviation Limit (%) = (Reserve Amount ÷ Ceiling Amount) × 100"

    )
    deviation_limit_fy1 = fields.Float(
        string="Deviation Limit (%)",
        compute='_compute_deviation_limit',
        store=True,
        readonly=True,
        digits=(5, 2),        
        help="Deviation Limit (%) = (Reserve Amount ÷ Ceiling Amount) × 100"
    )
    deviation_limit_fy2 = fields.Float(
        string="Deviation Limit (%)",
        compute='_compute_deviation_limit',
        store=True,
        readonly=True,
        digits=(5, 2),
        help="Deviation Limit (%) = (Reserve Amount ÷ Ceiling Amount) × 100"
    )

    approved_deviation_limit_fy = fields.Float(
        string="Approved Deviation Limit (%)",
        digits=(5, 2),
        help="Approved Deviation (%) = User-approved deviation limit (must not exceed system deviation limit)"
    )
    approved_deviation_limit_fy1 = fields.Float(
        string="Approved Deviation Limit (%)",
        digits=(5, 2),
        help="Approved Deviation (%) = User-approved deviation limit (must not exceed system deviation limit)"
    )
    approved_deviation_limit_fy2 = fields.Float(
        string="Approved Deviation Limit (%)",
        digits=(5, 2),
        help="Approved Deviation (%) = User-approved deviation limit (must not exceed system deviation limit)"
    )
    
    # ---------------- LABEL FIELDS FOR TOOLTIP ----------------

    variance_label = fields.Char(
        default="Variance",
        help="{Variance} = {Ceiling Amount} - {Total Planned Expenditure}"
    )
    variance_label_fy1 = fields.Char(
        default="Variance",
        help="{Variance} = {Ceiling Amount} - {Total Planned Expenditure}"
    )
    variance_label_fy2 = fields.Char(
        default="Variance",
        help="{Variance} = {Ceiling Amount} - {Total Planned Expenditure}"
    )

    deviation_limit_label = fields.Char(
        default="Deviation Limit",
        help="{Deviation Limit (%)} = ({Reserve Amount} ÷ {Ceiling Amount}) × 100"
    )
    deviation_limit_label_fy1 = fields.Char(
        default="Deviation Limit",
        help="{Deviation Limit (%)} = ({Reserve Amount} ÷ {Ceiling Amount}) × 100"
    )
    deviation_limit_label_fy2 = fields.Char(
        default="Deviation Limit",
        help="{Deviation Limit (%)} = ({Reserve Amount} ÷ {Ceiling Amount}) × 100"
    )

    approved_deviation_label = fields.Char(
        default="Approved Deviation Limit",
        help="{Approved Deviation (%)} = {User-approved deviation limit (must not exceed system deviation limit)}"
    )
    approved_deviation_label_fy1 = fields.Char(
        default="Approved Deviation Limit",
        help="{Approved Deviation (%)} = {User-approved deviation limit (must not exceed system deviation limit)}"
    )
    approved_deviation_label_fy2 = fields.Char(
        default="Approved Deviation Limit",
        help="{Approved Deviation (%)} = {User-approved deviation limit (must not exceed system deviation limit)}"
    )
    
    sector_ids = fields.One2many(
        'budget.strategic.sector.line',
        'strategiic_ceiling_id',
        string="Sectors"
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('approved', 'Approved'),        
        ], 'Status', default='draft')
    
    # JSON field consumed by tbip_header_group widget to render dynamic year labels
    expenditure_groups_json = fields.Char(compute='_compute_groups_json', store=False)
    revenue_groups_json = fields.Char(compute='_compute_groups_json', store=False)
    active = fields.Boolean(string="Active", default=True, tracking=True)

 

    # Column groups for the tbip_header_group widget — defined once, shared across all records
    _EXP_COLS = [
        ["fy_minus_2_planned_amount"],
        ["fy_minus_1_planned_amount"],
        ["planned_amount",None],
        ["plus_1_projected_amount",None],
        ["plus_2_projected_amount",None],

    ]
    _REV_COLS = [
        ["fy_minus_2_planned_amount"],
        ["fy_minus_1_planned_amount"],
        ["planned_amount", None],
        ["plus_1_projected_amount", None],
        ["plus_2_projected_amount", None],
    ]
    _HDR_COLOR ="#adb8c9"

    budget_plan_count = fields.Integer(compute='_compute_budget_plan_count', string='Budget Plans')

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
        """Another ACTIVE ceiling for the same budget year and company."""
        self.ensure_one()
        if not self.fiscal_year_id or not self.active:
            return self.browse()
        return self.search([
            ('id', 'not in', ([self._origin.id] if self._origin.id else []) + (exclude_ids or [])),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', self.company_id.id),
        ], limit=1)

    @api.constrains('fiscal_year_id', 'company_id', 'active')
    def _check_unique_fiscal_year(self):
        exclude_ids = self.env.context.get('year_unique_exclude_ids') or []
        for rec in self:
            duplicate = rec._get_year_duplicate(exclude_ids)
            if duplicate:
                raise ValidationError(_(
                    "A Strategic Ceiling (%(name)s) already exists for budget "
                    "year %(year)s.",
                    name=duplicate.name,
                    year=rec.fiscal_year_id.display_name,
                ))

    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_unique(self):
        for rec in self:
            duplicate = rec._get_year_duplicate()
            if duplicate:
                raise ValidationError(_(
                    "A Strategic Ceiling (%(name)s) already exists for budget "
                    "year %(year)s.",
                    name=duplicate.name,
                    year=rec.fiscal_year_id.display_name,
                ))

    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'approved':
            self._validate_reserve_je_config()
            self._create_reserve_journal_entry()
        return res

    def _get_reserve_config_line(self):
        self.ensure_one()
        return self.env['budget.account.config'].sudo()._get_config_line(
            self.fiscal_year_id, 'reserve', self.company_id)

    def _get_reserve_je_amount(self):
        # Current-FY reserve. Switch to reserve_amount_plus1 / _plus2 if needed.
        self.ensure_one()
        return self.reserve_fy

    def _validate_reserve_je_config(self):
        for rec in self:
            line = rec._get_reserve_config_line()
            if line and not line.post_entry:
                continue
            if not line:
                raise ValidationError(_(
                    "No 'Reserve' account configuration found for budget year "
                    "'%s'. Configure it under Budget > Configuration > Budget "
                    "Account Configuration before approving."
                ) % (rec.fiscal_year_id.display_name or ''))
            missing = []
            if not line.journal_id:
                missing.append(_("Journal"))
            if not line.debit_account_id:
                missing.append(_("Debit Account"))
            if not line.credit_account_id:
                missing.append(_("Credit Account"))
            if missing:
                raise ValidationError(_(
                    "Strategic Ceiling reserve journal configuration is incomplete "
                    "for budget year '%(fy)s'. Missing: %(fields)s."
                ) % {'fy': rec.fiscal_year_id.display_name or '',
                     'fields': ", ".join(missing)})

    def _create_reserve_journal_entry(self):
        Move = self.env['account.move'].sudo()
        for rec in self:
            if rec.sc_move_id:
                continue
            line = rec._get_reserve_config_line()
            if not line or not line.post_entry:
                continue
            amount = rec._get_reserve_je_amount()
            if not amount:
                continue
            label = _("Strategic Ceiling Reserve %s") % (rec.display_name or '')
            move = Move.create({
                'move_type': 'entry',
                'journal_id': line.journal_id.id,
                'date': fields.Date.context_today(rec),
                'ref': label,
                'segment1': line.segment1.id or False,
                'segment2': line.segment2.id or False,
                'line_ids': [
                    (0, 0, {'name': label, 'account_id': line.debit_account_id.id,
                            'debit': amount, 'credit': 0.0}),
                    (0, 0, {'name': label, 'account_id': line.credit_account_id.id,
                            'debit': 0.0, 'credit': amount}),
                ],
            })
            move.action_post()
            rec.sc_move_id = move.id
        return True

    def _compute_budget_plan_count(self):
        for rec in self:
            rec.budget_plan_count = self.env['budget.plan'].search_count([
                ('from_fiscal_year_id', '=', rec.fiscal_year_id.id)
            ]) if rec.fiscal_year_id else 0

    def action_view_budget_plans(self):
        self.ensure_one()
        plans = self.env['budget.plan'].search([('from_fiscal_year_id', '=', self.fiscal_year_id.id)])
        action = self.env['ir.actions.act_window']._for_xml_id('tbip_budget_plan.action_budget_plan')
        action['view_mode'] = 'list,form'
        action['views'] = [(False, 'list'), (False, 'form')]
        action['domain'] = [('id', 'in', plans.ids)]
        return action

 

    @api.depends('fiscal_year_id')
    def _compute_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                year = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)

            
            # labels = [str(year), str(year + 1), str(year + 2)] if year else ["FY", "FY+1", "FY+2"]

            labels = [
                str(year - 2),
                str(year - 1),
                str(year),
                str(year + 1),
                str(year + 2),
            ] if year else ["FY-2", "FY-1", "FY", "FY+1", "FY+2"]
            rec.expenditure_groups_json = json.dumps([
                {"label": lbl, "columns": cols}
                for lbl, cols in zip(labels, self._EXP_COLS)
            ])
            rec.revenue_groups_json = json.dumps([
                {"label": lbl, "columns": cols}
                for lbl, cols in zip(labels, self._REV_COLS)
            ])

 

    def _build_groups_json(self, col_defs, labels):
        year_idx = 0
        groups = []
        for entry in col_defs:
            if entry is None:
                groups.append({"label": "", "span": 1})
            else:
                groups.append({"label": labels[year_idx], "columns": entry})
                year_idx += 1
        return json.dumps(groups)
    
    
    @api.onchange('approved_deviation_limit_fy', 'approved_deviation_limit_fy1', 'approved_deviation_limit_fy2')
    def _onchange_approved_deviation(self):
        checks = [
            (self.approved_deviation_limit_fy, self.deviation_limit_fy, self.reserve_fy_label),
            (self.approved_deviation_limit_fy1, self.deviation_limit_fy1, self.reserve_fy1_label),
            (self.approved_deviation_limit_fy2, self.deviation_limit_fy2, self.reserve_fy2_label),
        ]
        for approved, limit, label in checks:
            approved_val = approved or 0.0
            limit_val = limit or 0.0

            if approved_val > 100.0:
                raise ValidationError(
                    _("Approved Deviation (%(approved)s%%) for %(label)s cannot exceed 100%%.",
                    approved=f"{approved_val:.2f}",
                    label=label,
                    )
                )

            if approved_val > limit_val:
                raise ValidationError(
                    _("Approved Deviation (%(approved)s%%) cannot exceed "
                    "Deviation Limit (%(limit)s%%) for %(label)s.",
                    approved=f"{approved_val:.2f}",
                    limit=f"{limit_val:.2f}",
                    label=label,
                    )
                )
        
    @api.onchange(
        'sector_ids',
        'sector_ids.fy_percentage',
        'sector_ids.fy_plus_1_percentage',
        'sector_ids.fy_plus_2_percentage'
    )
    def _onchange_check_percentage_total(self):
        for rec in self:
            total_fy = sum(rec.sector_ids.mapped('fy_percentage'))
            
            total_fy1 = sum(rec.sector_ids.mapped('fy_plus_1_percentage'))
            total_fy2 = sum(rec.sector_ids.mapped('fy_plus_2_percentage'))

            if total_fy > 1 :
                raise ValidationError(_("total percentage cannot exceed 100%"))

            if total_fy1 > 1:
                raise ValidationError(_("total percentage cannot exceed 100%"))

            if total_fy2 > 1:
                raise ValidationError(_("total percentage cannot exceed 100%"))
    @api.constrains(
        'approved_deviation_limit_fy', 'approved_deviation_limit_fy1', 'approved_deviation_limit_fy2',
        'deviation_limit_fy', 'deviation_limit_fy1', 'deviation_limit_fy2'
    )
    def _check_approved_deviation(self):
        for rec in self:
            checks = [
                (rec.approved_deviation_limit_fy, rec.deviation_limit_fy, rec.reserve_fy_label),
                (rec.approved_deviation_limit_fy1, rec.deviation_limit_fy1, rec.reserve_fy1_label),
                (rec.approved_deviation_limit_fy2, rec.deviation_limit_fy2, rec.reserve_fy2_label),
            ]
            for approved, limit, label in checks:
                approved_val = approved or 0.0
                limit_val = limit or 0.0

                if approved_val > 100.0:
                    raise ValidationError(
                        _("Approved Deviation (%(approved)s%%) for %(label)s cannot exceed 100%%.",
                        approved=f"{approved_val:.2f}",
                        label=label,
                        )
                    )

                if approved_val > limit_val:
                    raise ValidationError(
                        _("Approved Deviation (%(approved)s%%) cannot exceed "
                        "Deviation Limit (%(limit)s%%) for %(label)s.",
                        approved=f"{approved_val:.2f}",
                        limit=f"{limit_val:.2f}",
                        label=label,
                        )
                    )

    @api.depends(
        'reserve_fy', 'reserve_fy1', 'reserve_fy2',
        'available_amount_fy', 'available_amount_fy1', 'available_amount_fy2'
    )
    def _compute_deviation_limit(self):
        for rec in self:
            pairs = [
                (rec.reserve_fy, rec.available_amount_fy, 'deviation_limit_fy'),
                (rec.reserve_fy1, rec.available_amount_fy1, 'deviation_limit_fy1'),
                (rec.reserve_fy2, rec.available_amount_fy2, 'deviation_limit_fy2'),
            ]
            for reserve, available, field_name in pairs:
                if available:
                    setattr(rec, field_name, float_round(
                        (reserve or 0.0) / available * 100.0,
                        precision_digits=2
                    ))
                else:
                    setattr(rec, field_name, 0.0)

    @api.depends(
        'available_amount_fy', 'available_amount_fy1', 'available_amount_fy2',
        'strategic_ceiling_expenditure_ids.planned_amount',
        'strategic_ceiling_expenditure_ids.plus_1_projected_amount',
        'strategic_ceiling_expenditure_ids.plus_2_projected_amount'
    )
    def _compute_available_variance(self):
        for rec in self:
            rec.variance_available_fy = (rec.available_amount_fy or 0.0) - sum(
                rec.strategic_ceiling_expenditure_ids.mapped('planned_amount')
            )
            rec.variance_available_fy1 = (rec.available_amount_fy1 or 0.0) - sum(
                rec.strategic_ceiling_expenditure_ids.mapped('plus_1_projected_amount')
            )
            rec.variance_available_fy2 = (rec.available_amount_fy2 or 0.0) - sum(
                rec.strategic_ceiling_expenditure_ids.mapped('plus_2_projected_amount')
            )

    @api.depends('fiscal_year_id')
    def _compute_expenditure_fy_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                # Use date_from to get the fiscal year
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            rec.total_expenditure_fy_label = f"{year}" if year else ""
            rec.total_expenditure_fy1_label = f"{year + 1}" if year else ""
            rec.total_expenditure_fy2_label = f"{year + 2}" if year else ""
            rec.reserve_fy_label = f"{year}" if year else ""
            rec.reserve_fy1_label = f"{year + 1}" if year else ""
            rec.reserve_fy2_label = f"{year + 2}" if year else ""
            rec.available_amount_fy_label = f"{year} Available Amount" if year else "Available Amount"
            rec.available_amount_fy1_label = f"{year + 1} Available Amount" if year else "Available Amount"
            rec.available_amount_fy2_label = f"{year + 2} Available Amount" if year else "Available Amount"

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '') == '':
                vals['name'] = self.env['ir.sequence'].next_by_code('tbip.budget.strategic.ceiling') or 'New'
        return super().create(vals_list)
    

    @api.depends(
        'total_expenditure_fy', 'reserve_fy',
        'total_expenditure_fy1', 'reserve_fy1',
        'total_expenditure_fy2', 'reserve_fy2'
    )
    def _compute_available_amount(self):
        for rec in self:
            rec.available_amount_fy = (
                (rec.total_expenditure_fy or 0.0) -
                (rec.reserve_fy or 0.0)
            )
            rec.available_amount_fy1 = (
                (rec.total_expenditure_fy1 or 0.0) -
                (rec.reserve_fy1 or 0.0)
            )
            rec.available_amount_fy2 = (
                (rec.total_expenditure_fy2 or 0.0) -
                (rec.reserve_fy2 or 0.0)
            )


    
    def _get_previous_fiscal_years(self, fy):
        if not fy or not fy.date_from:
            return (False, False)
    
        year = fy.date_from.year
    
        fy_model = self.env['account.fiscal.year']
    
        fy_minus_1 = fy_model.search([
            ('date_from', '>=', f'{year-1}-01-01'),
            ('date_from', '<=', f'{year-1}-12-31')
        ], limit=1)
    
        fy_minus_2 = fy_model.search([
            ('date_from', '>=', f'{year-2}-01-01'),
            ('date_from', '<=', f'{year-2}-12-31')
        ], limit=1)
    
        return fy_minus_1, fy_minus_2
    
    def _get_column_year_labels(self):
        """{field_name: 'YYYY Label'} based on the selected Budget Year."""
        fy = self[:1].fiscal_year_id
        date = (fy.date_from or fy.date_to) if fy else False
        year = date.year if date else None

        def lbl(offset, text):
            if year:
                return f"{year + offset} {text}"
            return f"FY{offset:+d} {text}" if offset else f"FY {text}"

        planned = _("Planned Amount")
        projected = _("Projected Amount")
        return {
            'fy_minus_2_planned_amount': lbl(-2, planned),
            'fy_minus_1_planned_amount': lbl(-1, planned),
            'planned_amount': lbl(0, planned),
            'plus_1_projected_amount': lbl(1, projected),
            'plus_2_projected_amount': lbl(2, projected),
        }
    
    def _get_previous_ceiling(self, fiscal_year):
        """Approved and active strategic ceiling of the given fiscal year."""
        if not fiscal_year:
            return self.browse()
        return self.search([
            ('fiscal_year_id', '=', fiscal_year.id),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ], order='id desc', limit=1)

    def _get_previous_planned_amount(self, prev_ceiling, o2m_field, ceiling_type_rec):
        """Planned amount of a ceiling type on a previous year's ceiling."""
        if not prev_ceiling:
            return 0.0
        lines = prev_ceiling[o2m_field].filtered(
            lambda l: l.budget_ceiling_type_id == ceiling_type_rec
        )
        return sum(lines.mapped('planned_amount'))

    def action_fetch_revenue_from_re(self):
        RevenueLine = self.env['budget.strategic.ceiling.line.revenue']
        for rec in self:
            planning = self.env['budget.planning'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('budget_category', '=', 'general_budget'),
            ], limit=1)

            if not planning:
                raise ValidationError(_("No Budget Planning found for selected Fiscal Year And Budget Category."))

            lines = planning.planning_line_ids
            if not lines:
                raise ValidationError(_("No planning lines found for the selected Fiscal Year."))

            income_lines = lines.filtered(
                lambda l: l.account_sub_chapter_id and
                          l.account_sub_chapter_id.chapter_type in ('income', 'debt_receipt')
            )
            if not income_lines:
                raise ValidationError(_("No income lines found in Budget Planning."))

            # Previous years: only approved AND active ceilings
            fy_minus_1, fy_minus_2 = rec._get_previous_fiscal_years(rec.fiscal_year_id)
            prev1 = rec._get_previous_ceiling(fy_minus_1)
            prev2 = rec._get_previous_ceiling(fy_minus_2)

            # Existing lines by ceiling type, so manually entered values are kept
            existing_by_type = {}
            for line in rec.strategic_ceiling_revenue_ids:
                type_id = line.budget_ceiling_type_id.id
                if type_id and type_id not in existing_by_type:
                    existing_by_type[type_id] = line

            ceiling_type_records = self.env['budget.ceiling.type'].search([
                ('type', 'in', ('tax', 'non_tax', 'centrally_managed')),
            ])

            kept_lines = RevenueLine
            for ceiling_type_rec in ceiling_type_records:
                filtered_lines = income_lines.filtered(
                    lambda l: ceiling_type_rec in l.account_sub_chapter_id.budget_ceiling_type_ids
                )
                if not filtered_lines:
                    continue

                vals = {
                    'ceiling_type': ceiling_type_rec.type,
                    'budget_ceiling_type_id': ceiling_type_rec.id,
                    'planned_amount': sum(filtered_lines.mapped('amt_current')),
                    'plus_1_projected_amount': sum(filtered_lines.mapped('amt_plus_1')),
                    'plus_2_projected_amount': sum(filtered_lines.mapped('amt_plus_2')),
                }

                existing = existing_by_type.get(ceiling_type_rec.id)

                # Fill FY-1 / FY-2 only when not already populated
                if not (existing and existing.fy_minus_1_planned_amount):
                    vals['fy_minus_1_planned_amount'] = rec._get_previous_planned_amount(
                        prev1, 'strategic_ceiling_revenue_ids', ceiling_type_rec)
                if not (existing and existing.fy_minus_2_planned_amount):
                    vals['fy_minus_2_planned_amount'] = rec._get_previous_planned_amount(
                        prev2, 'strategic_ceiling_revenue_ids', ceiling_type_rec)

                if existing:
                    existing.write(vals)
                    kept_lines |= existing
                else:
                    vals['strategic_ceiling_revenue_id'] = rec.id
                    kept_lines |= RevenueLine.create(vals)

            # Remove lines whose ceiling type no longer has planning data
            (rec.strategic_ceiling_revenue_ids - kept_lines).unlink()
    
    def action_fetch_expenditure_from_re(self):
        ExpLine = self.env['budget.strategic.ceiling.line.expenditure']
        for rec in self:
            planning = self.env['budget.planning'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('budget_category', '=', 'general_budget'),
            ], limit=1)

            if not planning:
                raise ValidationError(_("No Budget Planning found for selected Fiscal Year And Budget Category."))

            lines = planning.planning_line_ids
            if not lines:
                raise ValidationError(_("No planning lines found for the selected Fiscal Year."))

            expense_lines = lines.filtered(
                lambda l: l.account_sub_chapter_id and
                          l.account_sub_chapter_id.chapter_type in ('expense', 'debt_payment')
            )
            if not expense_lines:
                raise ValidationError(_("No expense lines found in Budget Planning."))

            # Previous years: only approved AND active ceilings
            fy_minus_1, fy_minus_2 = rec._get_previous_fiscal_years(rec.fiscal_year_id)
            prev1 = rec._get_previous_ceiling(fy_minus_1)
            prev2 = rec._get_previous_ceiling(fy_minus_2)

            # Existing lines by ceiling type, so manual values and L2 links are kept
            existing_by_type = {}
            for line in rec.strategic_ceiling_expenditure_ids:
                type_id = line.budget_ceiling_type_id.id
                if type_id and type_id not in existing_by_type:
                    existing_by_type[type_id] = line

            ceiling_type_records = self.env['budget.ceiling.type'].search([
                ('type', 'in', ('recurrent_expenditure',
                                'capital_expenditure',
                                'centrally_managed_expenses')),
            ])

            kept_lines = ExpLine
            for ceiling_type_rec in ceiling_type_records:
                filtered_lines = expense_lines.filtered(
                    lambda l: ceiling_type_rec in l.account_sub_chapter_id.budget_ceiling_type_ids
                )
                if not filtered_lines:
                    continue

                vals = {
                    'ceiling_type': ceiling_type_rec.type,
                    'budget_ceiling_type_id': ceiling_type_rec.id,
                }

                existing = existing_by_type.get(ceiling_type_rec.id)

                # Fill FY-1 / FY-2 only when not already populated
                if not (existing and existing.fy_minus_1_planned_amount):
                    vals['fy_minus_1_planned_amount'] = rec._get_previous_planned_amount(
                        prev1, 'strategic_ceiling_expenditure_ids', ceiling_type_rec)
                if not (existing and existing.fy_minus_2_planned_amount):
                    vals['fy_minus_2_planned_amount'] = rec._get_previous_planned_amount(
                        prev2, 'strategic_ceiling_expenditure_ids', ceiling_type_rec)

                if existing:
                    existing.write(vals)
                    kept_lines |= existing
                else:
                    vals['strategic_ceiling_expenditure_id'] = rec.id
                    kept_lines |= ExpLine.create(vals)

            (rec.strategic_ceiling_expenditure_ids - kept_lines).unlink()

            rec.write({
                'total_expenditure_fy': abs(planning.net_re),
                'total_expenditure_fy1': abs(planning.net_re_fy_plus_1),
                'total_expenditure_fy2': abs(planning.net_re_fy_plus_2),
            })
            
            
    @api.constrains(
        'strategic_ceiling_expenditure_ids',
        'available_amount_fy', 'available_amount_fy1', 'available_amount_fy2'
    )
    def _check_expenditure_vs_available(self):
        for rec in self:
            checks = [
                ('planned_amount', rec.available_amount_fy, rec.available_amount_fy_label),
                ('plus_1_projected_amount', rec.available_amount_fy1, rec.available_amount_fy1_label),
                ('plus_2_projected_amount', rec.available_amount_fy2, rec.available_amount_fy2_label),
            ]
            for field_name, available, label in checks:
                total = sum(rec.strategic_ceiling_expenditure_ids.mapped(field_name))
                if total > available:
                    excess = total - available
                    raise ValidationError(
                        _(
                            "Total expenditure %(total)s exceeds "
                            "%(label)s (%(available)s) by %(excess)s.",
                            total=f"{total:,.2f}",
                            label=label,
                            available=f"{available:,.2f}",
                            excess=f"{excess:,.2f}",
                        )
                    )
    def action_load_sectors(self):
        self.ensure_one()
    
        sectors = self.env['organization.sector'].search([], order="id")
    
        existing_sector_ids = set(self.sector_ids.mapped('sector_id').ids)
    
        lines = []
        seq = 1
    
        # keep existing lines first (IMPORTANT)
        for line in self.sector_ids.sorted('priority'):
            lines.append((4, line.id))
            seq = max(seq, line.priority + 1)
    
        # add missing sectors
        for sector in sectors:
            if sector.id not in existing_sector_ids:
                lines.append((0, 0, {
                    'sector_id': sector.id,
                    'priority': seq,
                }))
                seq += 1
    
        self.sector_ids = lines


class BudgetStrategicCeilingLineRevenue(models.Model):
    _name = 'budget.strategic.ceiling.line.revenue'
    _description = 'Budget Strategic Ceiling Line Revenue'
    
    
    strategic_ceiling_revenue_id = fields.Many2one(
        'budget.strategic.ceiling',
        string="Budget Strategic Ceiling",
        ondelete='cascade'
    )
    company_id = fields.Many2one(
	    'res.company',
	    string="Company",
	    related='strategic_ceiling_revenue_id.company_id',
	    store=True,
	    readonly=True
	)

    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)

    l2_id = fields.Many2one(
        'budget.strategic.revenue.l2',
        string="Revenue L2"
    )
    
    def action_open_revenue_l2(self):
        self.ensure_one()
        l2 = self.l2_id
        if not l2:
            l2 = self.env['budget.strategic.revenue.l2'].create({
                'revenue_line_id': self.id,
            })
            self.l2_id = l2.id
        #l2._populate_l2_lines_from_domain()
        year_focus = self.env.context.get('year_focus', 'current')
        return {
            'type': 'ir.actions.act_window',
            'name': _("Revenue L2"),
            'res_model': 'budget.strategic.revenue.l2',
            'res_id': l2.id,
            'view_mode': 'form',
            'views': [(self.env.ref('tbip_budget_control.view_strategic_revenue_l2_form').id, 'form')],
            'target': 'current',
            'context': {'year_focus': year_focus},
        }

    fy_minus_1_planned_amount = fields.Monetary(string="Planned Amount FY1")
    fy_minus_2_planned_amount = fields.Monetary(string="Planned Amount FY2")  
    fy_minus_1_tier1_central = fields.Monetary(string="Central FY-1")
    fy_minus_1_tier1_local = fields.Monetary(string="Local FY-1")    
    fy_minus_2_tier1_central = fields.Monetary(string="Central FY-2")
    fy_minus_2_tier1_local = fields.Monetary(string="Local FY-2")
    
    planned_amount=fields.Monetary(string="Planned Amount")
    fy_tier1_central=fields.Monetary(string="Central FY")
    fy_tier1_local=fields.Monetary(string="Local FY")
    plus_1_projected_amount = fields.Monetary(string="Projected Amount") 
    fy_1_tier1_central=fields.Monetary(string="Central FY1")
    fy_1_tier1_local=fields.Monetary(string="Local FY1")
    plus_2_projected_amount = fields.Monetary(string="Projected Amount FY2")
    fy_2_tier1_central=fields.Monetary(string="Central FY2")
    fy_2_tier1_local=fields.Monetary(string="Local FY2")
    


    ceiling_type = fields.Selection(
        selection=[
            ('tax', 'Tax'),
            ('non_tax', 'Non-Tax'),
            ('centrally_managed', 'Centrally Managed Revenue'),
            ('recurrent_expenditure', 'Recurrent Expenditure'),
            ('capital_expenditure', 'Capital Expenditure'),
            ('centrally_managed_expenses', 'Centrally Managed Expenses'),  # ADD THIS

        ],
        string="Ceiling Type - Config",
        store=True
    )
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
    )

    label_fy_minus_2_planned_amount = fields.Char(compute='_compute_year_labels')
    label_fy_minus_1_planned_amount = fields.Char(compute='_compute_year_labels')
    label_planned_amount = fields.Char(compute='_compute_year_labels')
    label_plus_1_projected_amount = fields.Char(compute='_compute_year_labels')
    label_plus_2_projected_amount = fields.Char(compute='_compute_year_labels')

    @api.depends('strategic_ceiling_revenue_id.fiscal_year_id',
                 'strategic_ceiling_revenue_id.fiscal_year_id.date_from')
    def _compute_year_labels(self):
        for rec in self:
            labels = rec.strategic_ceiling_revenue_id._get_column_year_labels()
            for fname, label in labels.items():
                rec[f'label_{fname}'] = label

    @api.constrains(
        'fy_minus_2_tier1_central', 'fy_minus_2_tier1_local', 'fy_minus_2_planned_amount',
        'fy_minus_1_tier1_central', 'fy_minus_1_tier1_local', 'fy_minus_1_planned_amount',
        'fy_tier1_central', 'fy_tier1_local', 'planned_amount',
        'fy_1_tier1_central', 'fy_1_tier1_local', 'plus_1_projected_amount',
        'fy_2_tier1_central', 'fy_2_tier1_local', 'plus_2_projected_amount'
    )
    def _check_tier_amounts(self):
        for rec in self:
            checks = [
                (rec.fy_minus_2_tier1_central, rec.fy_minus_2_tier1_local, rec.fy_minus_2_planned_amount),             
                (rec.fy_minus_1_tier1_central, rec.fy_minus_1_tier1_local, rec.fy_minus_1_planned_amount),
                (rec.fy_tier1_central, rec.fy_tier1_local, rec.planned_amount),
                (rec.fy_1_tier1_central, rec.fy_1_tier1_local, rec.plus_1_projected_amount),
                (rec.fy_2_tier1_central, rec.fy_2_tier1_local, rec.plus_2_projected_amount),
            ]

            for central, local, limit in checks:
                if (central or 0.0) + (local or 0.0) > (limit or 0.0):
                    raise ValidationError(
                        _("Tier1 Central + Local cannot exceed the planned amount.")
                    )



class BudgetStrategicCeilingLineExpenditure(models.Model):
    _name = 'budget.strategic.ceiling.line.expenditure'
    _description = 'Budget Strategic Ceiling Line Expenditure'


    strategic_ceiling_expenditure_id = fields.Many2one(
        'budget.strategic.ceiling',
        string="Budget Strategic Ceiling",
        ondelete='cascade'
    )
    company_id = fields.Many2one(
	    'res.company',
	    string="Company",
	    related='strategic_ceiling_expenditure_id.company_id',
	    store=True,
	    readonly=True
	)

    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    
    fy_minus_1_planned_amount = fields.Monetary(string="Planned Amount FY1")
    fy_minus_2_planned_amount = fields.Monetary(string="Planned Amount FY2")  
    fy_minus_1_tier1_central = fields.Monetary(string="Central FY-1")
    fy_minus_1_tier1_local = fields.Monetary(string="Local FY-1")    
    fy_minus_2_tier1_central = fields.Monetary(string="Central FY-2")
    fy_minus_2_tier1_local = fields.Monetary(string="Local FY-2")
    
    planned_amount=fields.Monetary(string="Planned Amount")
    fy_tier1_central=fields.Monetary(string="Central FY1")
    fy_tier1_local=fields.Monetary(string="Local FY1")
    plus_1_projected_amount = fields.Monetary(string="Projected Amount") 
    fy_1_tier1_central=fields.Monetary(string="Central FY+1")
    fy_1_tier1_local=fields.Monetary(string="Local FY+1")
    plus_2_projected_amount = fields.Monetary(string="Projected Amount")
    fy_2_tier1_central=fields.Monetary(string="Central FY2")
    fy_2_tier1_local=fields.Monetary(string="Local FY2")
    

    ceiling_type = fields.Selection(
        selection=[
            ('tax', 'Tax'),
            ('non_tax', 'Non-Tax'),
            ('centrally_managed', 'Centrally Managed Revenue'),
            ('recurrent_expenditure', 'Recurrent Expenditure'),
            ('capital_expenditure', 'Capital Expenditure'),
            ('centrally_managed_expenses', 'Centrally Managed Expenses'),
        ],
        string="Ceiling Type - Config",
        store=True
    )
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
    )

    recurrent_l2_id = fields.Many2one(
        'budget.strategic.recurrent.l2',
        string="Recurrent L2"
    )

    label_fy_minus_2_planned_amount = fields.Char(compute='_compute_year_labels')
    label_fy_minus_1_planned_amount = fields.Char(compute='_compute_year_labels')
    label_planned_amount = fields.Char(compute='_compute_year_labels')
    label_plus_1_projected_amount = fields.Char(compute='_compute_year_labels')
    label_plus_2_projected_amount = fields.Char(compute='_compute_year_labels')

    @api.depends('strategic_ceiling_expenditure_id.fiscal_year_id',
                 'strategic_ceiling_expenditure_id.fiscal_year_id.date_from')
    def _compute_year_labels(self):
        for rec in self:
            labels = rec.strategic_ceiling_expenditure_id._get_column_year_labels()
            for fname, label in labels.items():
                rec[f'label_{fname}'] = label

    def action_open_recurrent_l2(self):
        self.ensure_one()
        l2 = self.recurrent_l2_id
        if not l2:
            l2 = self.env['budget.strategic.recurrent.l2'].create({
                'expenditure_line_id': self.id,
            })
            self.recurrent_l2_id = l2.id
        #l2._populate_l2_lines_from_domain()
        year_focus = self.env.context.get('year_focus', 'current')
        return {
            'type': 'ir.actions.act_window',
            'name': _("Recurrent L2"),
            'res_model': 'budget.strategic.recurrent.l2',
            'res_id': l2.id,
            'view_mode': 'form',
            'views': [(self.env.ref(
                'tbip_budget_control.view_strategic_recurrent_l2_form').id, 'form')],
            'target': 'current',
            'context': {'year_focus': year_focus},
        }

    variance_fy = fields.Monetary(
        string="Variance",
        currency_field='currency_id',
        compute='_compute_variance',
        store=True,
        readonly=True
    )
    
    
    variance_fy1 = fields.Monetary(
        string="Variance FY1",
        currency_field='currency_id',
        compute='_compute_variance',
        store=True,
        readonly=True
    )
    
    
    variance_fy2 = fields.Monetary(
        string="Variance FY2",
        currency_field='currency_id',
        compute='_compute_variance',
        store=True,
        readonly=True
    )
    
    variance_fy_minus_1 = fields.Monetary(
        string="Variance FY-1",
        currency_field='currency_id',
        compute='_compute_variance',
        store=True,
        readonly=True
    )
    
    variance_fy_minus_2 = fields.Monetary(
        string="Variance FY-2",
        currency_field='currency_id',
        compute='_compute_variance',
        store=True,
        readonly=True
    )
        
    
    
    
    @api.onchange(
        'fy_minus_2_tier1_central', 'fy_minus_2_tier1_local',
        'fy_minus_1_tier1_central', 'fy_minus_1_tier1_local',
        'fy_tier1_central', 'fy_tier1_local',
        'fy_1_tier1_central', 'fy_1_tier1_local',
        'fy_2_tier1_central', 'fy_2_tier1_local'
    )
    def _onchange_tier_amounts(self):
        tier_fields = [
            'fy_minus_2_tier1_central', 'fy_minus_2_tier1_local',
            'fy_minus_1_tier1_central', 'fy_minus_1_tier1_local',
            'fy_tier1_central', 'fy_tier1_local',
            'fy_1_tier1_central', 'fy_1_tier1_local',
            'fy_2_tier1_central', 'fy_2_tier1_local',
        ]

        if self.ceiling_type == 'capital_expenditure':
            if any(self[f] for f in tier_fields):
                # Revert all tier fields back to zero/empty before raising,
                # so the blocked value doesn't linger in the form state.
                for f in tier_fields:
                    self[f] = 0.0
                raise ValidationError(_(
                    "Central/Local amounts cannot be set for Capital Expenditure rows."
                ))

        checks = [
            (self.fy_minus_2_tier1_central, self.fy_minus_2_tier1_local, self.fy_minus_2_planned_amount),
            (self.fy_minus_1_tier1_central, self.fy_minus_1_tier1_local, self.fy_minus_1_planned_amount),
            (self.fy_tier1_central, self.fy_tier1_local, self.planned_amount),
            (self.fy_1_tier1_central, self.fy_1_tier1_local, self.plus_1_projected_amount),
            (self.fy_2_tier1_central, self.fy_2_tier1_local, self.plus_2_projected_amount),
        ]

        for central, local, limit in checks:
            tier_sum = (central or 0.0) + (local or 0.0)
            limit_val = limit or 0.0
            if tier_sum > limit_val:
                excess = tier_sum - limit_val
                raise ValidationError(
                    _("Tier1 Central (%(central)s) + Tier1 Local (%(local)s) = %(total)s "
                    "exceeds the planned amount (%(limit)s). Excess: %(excess)s.",
                    central=f"{central or 0.0:,.2f}",
                    local=f"{local or 0.0:,.2f}",
                    total=f"{tier_sum:,.2f}",
                    limit=f"{limit_val:,.2f}",
                    excess=f"{excess:,.2f}",
                    )
                )
    

    @api.depends(
        'recurrent_l2_id.l2_variance',
        'recurrent_l2_id.l2_variance_plus1',
        'recurrent_l2_id.l2_variance_plus2',
    )
    def _compute_variance(self):
        for rec in self:
            l2 = rec.recurrent_l2_id
            rec.variance_fy = l2.l2_variance if l2 else 0.0
            rec.variance_fy1 = l2.l2_variance_plus1 if l2 else 0.0
            rec.variance_fy2 = l2.l2_variance_plus2 if l2 else 0.0
            rec.variance_fy_minus_1 = 0.0
            rec.variance_fy_minus_2 = 0.0




    @api.constrains(
    'fy_minus_2_tier1_central', 'fy_minus_2_tier1_local', 'fy_minus_2_planned_amount',
    'fy_minus_1_tier1_central', 'fy_minus_1_tier1_local', 'fy_minus_1_planned_amount',
    'fy_tier1_central', 'fy_tier1_local', 'planned_amount',
    'fy_1_tier1_central', 'fy_1_tier1_local', 'plus_1_projected_amount',
    'fy_2_tier1_central', 'fy_2_tier1_local', 'plus_2_projected_amount'
    )
    def _check_tier_amounts(self):
        for rec in self:
            checks = [
                
                (rec.fy_minus_2_tier1_central, rec.fy_minus_2_tier1_local, rec.fy_minus_2_planned_amount),
                (rec.fy_minus_1_tier1_central, rec.fy_minus_1_tier1_local, rec.fy_minus_1_planned_amount),
                (rec.fy_tier1_central, rec.fy_tier1_local, rec.planned_amount),
                (rec.fy_1_tier1_central, rec.fy_1_tier1_local, rec.plus_1_projected_amount),
                (rec.fy_2_tier1_central, rec.fy_2_tier1_local, rec.plus_2_projected_amount),
            ]
    
            for central, local, limit in checks:
                tier_sum = (central or 0.0) + (local or 0.0)
                limit_val = limit or 0.0
                if tier_sum > limit_val:
                    excess = tier_sum - limit_val
                    raise ValidationError(
                        _("Tier1 Central (%(central)s) + Tier1 Local (%(local)s) = %(total)s "
                        "exceeds the planned amount (%(limit)s). Excess: %(excess)s.",
                        central=f"{central or 0.0:,.2f}",
                        local=f"{local or 0.0:,.2f}",
                        total=f"{tier_sum:,.2f}",
                        limit=f"{limit_val:,.2f}",
                        excess=f"{excess:,.2f}",
                        )
                    )



class BudgetStrategicCeilingLine(models.Model):
    _name = 'budget.strategic.ceiling.line'
    _description = 'Budget Strategic Ceiling Line'
    _rec_name = 'indent_name'
    
    
    strategic_ceiling_id = fields.Many2one(
        'budget.strategic.ceiling',
        string="Budget Strategic Ceiling",
        ondelete='cascade'
    )
    company_id = fields.Many2one(
	    'res.company',
	    string="Company",
	    related='strategic_ceiling_id.company_id',
	    store=True,
	    readonly=True
	)

    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_id = fields.Many2one(
        "account.account", 
        string="Account",domain="[('company_ids', 'in', [company_id])]",
    context={'show_parent_account': True}

    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)

    accounts_control = fields.Boolean(default=False)

    indent_name = fields.Char(compute="_compute_indent_name",string="Account Name")
    sequence = fields.Integer(default=10, string="Sequence")
    seq=fields.Integer(string="Line No.")
    
    parent_line_id = fields.Many2one(
    'budget.ceiling.line',
    string="Parent Line"
        )
    
    planned_amount=fields.Monetary(string="Planned Amount FY")
    fy_tier1_central=fields.Monetary(string="Tier1 Central FY")
    fy_tier1_local=fields.Monetary(string="Tier1 Local FY")
    plus_1_projected_amount = fields.Monetary(string="FY1 Projected Amount") 
    fy_1_tier1_central=fields.Monetary(string="Tier1 Central FY1")
    fy_1_tier1_local=fields.Monetary(string="Tier1 Local FY1")
    plus_2_projected_amount = fields.Monetary(string="FY2 Projected Amount")
    fy_2_tier1_central=fields.Monetary(string="Tier1 Central FY2")
    fy_2_tier1_local=fields.Monetary(string="Tier1 Local FY+2")

    label_planned_amount = fields.Char(store=False)
    fy_tier1_central_label = fields.Char(store=False)
    fy_tier1_local_label = fields.Char(store=False)
    label_plus_1_projected_amount = fields.Char(store=False)
    fy_1_tier1_central_label = fields.Char(store=False)
    fy_1_tier1_local_label = fields.Char(store=False)
    label_plus_2_projected_amount = fields.Char(store=False)
    fy_2_tier1_central_label = fields.Char(store=False)
    fy_2_tier1_local_label = fields.Char(store=False)

    budget_type_id=fields.Many2one('budget.type',string="Budget Type")


    @api.constrains(
        'fy_tier1_central', 'fy_tier1_local', 'planned_amount',
        'fy_1_tier1_central', 'fy_1_tier1_local', 'plus_1_projected_amount',
        'fy_2_tier1_central', 'fy_2_tier1_local', 'plus_2_projected_amount'
    )
    def _check_tier_amounts(self):
        for rec in self:
            checks = [
                (rec.fy_tier1_central, rec.fy_tier1_local, rec.planned_amount),
                (rec.fy_1_tier1_central, rec.fy_1_tier1_local, rec.plus_1_projected_amount),
                (rec.fy_2_tier1_central, rec.fy_2_tier1_local, rec.plus_2_projected_amount),
            ]

            for central, local, limit in checks:
                if (central or 0.0) + (local or 0.0) > (limit or 0.0):
                    raise ValidationError(
                        _("Tier1 Central + Local cannot exceed the planned amount.")
                    )
    
  
    def _compute_indent_name(self):
        for rec in self:
            account = rec.account_id.with_context(show_parent_account=True)
            code = account.code or ''
            name = account.name or ''
            rec.indent_name = f"{code} {name}"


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
        # print("------------get_views--------")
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
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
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

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False),('tier_type_id','=', tier_type_id)]")
            else:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False),('tier_type_id','=', tier_type_id)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    

class BudgetStrategicSectorLine(models.Model):
    _name = 'budget.strategic.sector.line'
    _description = 'Strategic Sector Line'

    strategiic_ceiling_id = fields.Many2one(
        'budget.strategic.ceiling',
        required=True,
        ondelete='cascade'
    )

    sector_id = fields.Many2one(
        'organization.sector',
        required=True,
        string="Sector Name"
    )
    
    
    code = fields.Char(related='sector_id.code', store=True)
    name = fields.Char(related='sector_id.name', store=True,string="Sector")
    priority = fields.Integer(string="Priority", default=lambda self: self._get_next_seq())
    fy_percentage = fields.Float(string="Percentage FY")
    fy_plus_1_percentage = fields.Float(string="Percentage FY+1")
    fy_plus_2_percentage = fields.Float(string="Percentage FY+2")
    
    fy_percentage_label = fields.Char(compute='_compute_percentage_labels', store=False)
    fy_plus_1_percentage_label = fields.Char(compute='_compute_percentage_labels', store=False)
    fy_plus_2_percentage_label = fields.Char(compute='_compute_percentage_labels', store=False)


    def _get_next_seq(self):
        last_record = self.search([('priority', '>', 0)], order="priority desc", limit=1)
        return (last_record.priority or 0) + 1 if last_record else 1
    @api.depends(
            'strategiic_ceiling_id.fiscal_year_id',
            'strategiic_ceiling_id.fiscal_year_id.date_from',
            'strategiic_ceiling_id.fiscal_year_id.date_to'
        )
    
    def _compute_percentage_labels(self):
        
        for rec in self:
            fy = rec.strategiic_ceiling_id.fiscal_year_id
            
            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            # helper
            def label(y, text):
                return f"{y} {text}" if y else _(text)

            rec.fy_percentage_label = label( "Minimum (%) -",year)
            rec.fy_plus_1_percentage_label = label( "Minimum (%) -",year + 1 if year else None)
            rec.fy_plus_2_percentage_label = label( "Minimum (%) -",year + 2 if year else None)




        


class BudgetStrategicRevenueL2(models.Model):
    _name = 'budget.strategic.revenue.l2'
    _description = 'Strategic Revenue L2'
    _inherit = ['mail.thread']
    _rec_name = 'name'

    name = fields.Char(
        string="Reference",
        compute='_compute_name',
        store=True,
    )
    revenue_line_id = fields.Many2one(
        'budget.strategic.ceiling.line.revenue',
        string="Revenue Line",
        ondelete='cascade'
    )

    l2_variance = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_l2_variance', store=True)
    l2_variance_plus1 = fields.Monetary(
        string="Variance FY1", currency_field='currency_id',
        compute='_compute_l2_variance', store=True)
    l2_variance_plus2 = fields.Monetary(
        string="Variance FY2", currency_field='currency_id',
        compute='_compute_l2_variance', store=True)

    @api.depends(
        'l2_line_ids.proposed_amount', 'planned_amount',
        'l2_line_plus1_ids.proposed_amount', 'planned_amount_plus1',
        'l2_line_plus2_ids.proposed_amount', 'planned_amount_plus2',
    )
    def _compute_l2_variance(self):
        for rec in self:
            rec.l2_variance = (rec.planned_amount or 0.0) - sum(rec.l2_line_ids.mapped('proposed_amount'))
            rec.l2_variance_plus1 = (rec.planned_amount_plus1 or 0.0) - sum(rec.l2_line_plus1_ids.mapped('proposed_amount'))
            rec.l2_variance_plus2 = (rec.planned_amount_plus2 or 0.0) - sum(rec.l2_line_plus2_ids.mapped('proposed_amount'))

    @api.depends('revenue_line_id', 'revenue_line_id.ceiling_type',
                 'revenue_line_id.strategic_ceiling_revenue_id.name')
    def _compute_name(self):
        for rec in self:
            line = rec.revenue_line_id
            ceiling_ref = line.strategic_ceiling_revenue_id.name if line and line.strategic_ceiling_revenue_id else ''
            ceiling_type = dict(line._fields['ceiling_type'].selection).get(line.ceiling_type, '') if line and line.ceiling_type else ''
            parts = [p for p in [ceiling_ref, ceiling_type] if p]
            rec.name = " - ".join(parts) or _("Revenue L2")
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        related='revenue_line_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)

    planned_amount = fields.Monetary(
        string="Planned Amount",
        related='revenue_line_id.planned_amount',
        readonly=True
    )
    planned_amount_plus1 = fields.Monetary(
        string="Planned Amount",
        related='revenue_line_id.plus_1_projected_amount',
        readonly=True
    )
    planned_amount_plus2 = fields.Monetary(
        string="Planned Amount",
        related='revenue_line_id.plus_2_projected_amount',
        readonly=True
    )
    ceiling_type = fields.Selection(
        related='revenue_line_id.ceiling_type',
        string="Ceiling Type",
        readonly=True,
    )
    parent_state = fields.Selection(
        related='revenue_line_id.strategic_ceiling_revenue_id.state',
        string="Parent Status",
        readonly=True,
    )
    l2_line_ids = fields.One2many(
        'budget.strategic.revenue.l2.line',
        'l2_id',
        string="L2 Lines",
        domain=[('year_type', '=', 'current')],
        context={'default_year_type': 'current'},
    )
    l2_line_plus1_ids = fields.One2many(
        'budget.strategic.revenue.l2.line',
        'l2_id',
        string="L2 Lines (+1)",
        domain=[('year_type', '=', 'plus1')],
        context={'default_year_type': 'plus1'},
    )
    l2_line_plus2_ids = fields.One2many(
        'budget.strategic.revenue.l2.line',
        'l2_id',
        string="L2 Lines (+2)",
        domain=[('year_type', '=', 'plus2')],
        context={'default_year_type': 'plus2'},
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        related='revenue_line_id.strategic_ceiling_revenue_id.fiscal_year_id',
        string="Budget Year", readonly=True)

    planned_amount_label = fields.Char(compute='_compute_year_labels')
    planned_amount_plus1_label = fields.Char(compute='_compute_year_labels')
    planned_amount_plus2_label = fields.Char(compute='_compute_year_labels')
    l2_variance_label = fields.Char(compute='_compute_year_labels')
    l2_variance_plus1_label = fields.Char(compute='_compute_year_labels')
    l2_variance_plus2_label = fields.Char(compute='_compute_year_labels')

    @api.depends('fiscal_year_id', 'fiscal_year_id.date_from', 'fiscal_year_id.date_to')
    def _compute_year_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            def lbl(offset, text):
                if year:
                    return f"{year + offset} {text}"
                return f"{text} (+{offset})" if offset else text

            rec.planned_amount_label = lbl(0, _("Planned Amount"))
            rec.planned_amount_plus1_label = lbl(1, _("Planned Amount"))
            rec.planned_amount_plus2_label = lbl(2, _("Planned Amount"))
            rec.l2_variance_label = lbl(0, _("Variance"))
            rec.l2_variance_plus1_label = lbl(1, _("Variance"))
            rec.l2_variance_plus2_label = lbl(2, _("Variance"))

    @api.constrains(
        'l2_line_ids', 'l2_line_ids.proposed_amount', 'planned_amount',
        'l2_line_plus1_ids', 'l2_line_plus1_ids.proposed_amount', 'planned_amount_plus1',
        'l2_line_plus2_ids', 'l2_line_plus2_ids.proposed_amount', 'planned_amount_plus2',
    )
    def _check_l2_proposed_total(self):
        for rec in self:
            checks = [
                (_("Current"), rec.l2_line_ids, rec.planned_amount),
                (_("Plus 1"), rec.l2_line_plus1_ids, rec.planned_amount_plus1),
                (_("Plus 2"), rec.l2_line_plus2_ids, rec.planned_amount_plus2),
            ]
            for label, lines, planned in checks:
                total = sum(lines.mapped('proposed_amount'))
                if (planned or 0.0) and total > (planned or 0.0):
                    raise ValidationError(_(
                        "%(year)s: the total proposed amount of the lines (%(total)s) "
                        "cannot exceed the Planned Amount (%(planned)s).",
                        year=label,
                        total=f"{total:,.2f}",
                        planned=f"{planned:,.2f}",
                    ))
    
    def action_notify_hods(self):
        self.ensure_one()
        recipients = self.env['res.users']
        for line in self.l2_line_ids:
            hod = line.segment1.hod_id if line.segment1 else False
            if hod:
                recipients |= hod
        if not recipients:
            raise UserError(_("No HODs found on the organizations in the lines."))
        self.message_notify(
            partner_ids=recipients.partner_id.ids,
            body=_("You have been notified regarding Strategic Revenue L2 targets."),
            subject=_("Strategic Revenue L2 Notification"),
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Notification sent"),
                'message': _("Notified %s HOD(s).") % len(recipients),
                'type': 'success',
                'sticky': False,
            }
        }

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        form_meta = res['views'].get('form')
        if not form_meta or not form_meta.get('arch'):
            return res
        arch_str = form_meta['arch']
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res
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
                user, allowed_field, self.env['account.analytic.account']
            )
            # allowed_ids = allowed_values.ids
            # node.set(
            #     "domain",
            #     f"[('id','child_of',{allowed_ids}),('block_entries','=',False),"
            #     f"('own_revenue_targets','=',True),"
            #     f"('revenue_tier_type_id.tier','=','1')]"
            # )

            allowed_ids = allowed_values.ids
            if allowed_ids:
                restrict = f"('id','child_of',{allowed_ids}),"
                org_restrict = ""
            else:
                restrict = ""
                org_restrict = f"('plan_id','=',{plan.id})," if field_name == 'segment1' else ""
            node.set(
                "domain",
                f"[{restrict}{org_restrict}('block_entries','=',False),"
                f"('own_revenue_targets','=',True),"
                f"('revenue_tier_type_id.tier','=','1')]"
            )

        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    
    def action_load_organizations(self):
        """Button: add an L2 line for every eligible organization
        (current, +1, +2). Organizations already in the lines are skipped,
        so it is safe to click again."""
        for rec in self:
            if rec.parent_state == 'approved':
                raise UserError(_(
                    "You cannot load organizations into an approved "
                    "Strategic Ceiling."))
        self._populate_l2_lines_from_domain()
        return True
    
    def _populate_l2_lines_from_domain(self):
        Line = self.env['budget.strategic.revenue.l2.line']
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        plan = self.env['account.analytic.plan'].search(
            [('segments', '=', 'segment1')], limit=1
        )
        if not plan or plan not in company_allowed_plans:
            return
        allowed_values = getattr(
            user, 'allowed_segment1_ids', self.env['account.analytic.account']
        )
        for rec in self:
            domain = [
                ('plan_id', '=', plan.id),
                ('block_entries', '=', False),
                ('own_revenue_targets', '=', True),
                ('revenue_tier_type_id.tier', '=', '1'),
            ]
            if allowed_values:
                domain.insert(0, ('id', 'in', allowed_values.ids))
            segments = self.env['account.analytic.account'].search(domain)
            if not segments:
                continue

            existing = {
                (l.segment1.id, l.year_type)
                for l in Line.sudo().search([('l2_id', '=', rec.id)])
            }

            vals = []
            for year_type in ('current', 'plus1', 'plus2'):
                for seg in segments:
                    if (seg.id, year_type) in existing:
                        continue
                    vals.append({
                        'l2_id': rec.id,
                        'segment1': seg.id,
                        'year_type': year_type,
                    })
            if vals:
                Line.create(vals)

class BudgetStrategicRevenueL2Line(models.Model):
    _name = 'budget.strategic.revenue.l2.line'
    _description = 'Strategic Revenue L2 Line'

    l2_id = fields.Many2one(
        'budget.strategic.revenue.l2',
        string="Revenue L2",
        ondelete='cascade'
    )
    year_type = fields.Selection(
        selection=[
            ('current', 'Current'),
            ('plus1', 'Plus 1'),
            ('plus2', 'Plus 2'),
        ],
        string="Year Type",
        default='current',
        required=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='l2_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)

    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Segment 1",
        domain="[('parent_id', '=', False)]"
    )
    proposed_amount = fields.Monetary(string="Proposed Amount")


class StrategicRevenueTarget(models.Model):
    _name = 'strategic.revenue.targets'
    _description = 'Strategic Revenue Target'
    _inherit = ['mail.thread', 'auth.document.mixin']

    name = fields.Char(string="Reference", default=lambda self: _('New'), copy=False, readonly=True)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string="Budget Year",
        required=True
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Segment 1",
        domain="[('parent_id', '=', False), ('own_revenue_targets', '=', True)]"
    )
    ceiling_type = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
        required=True,
        readonly=True
    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)

    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string="Status",
        default='draft',
        tracking=True,
    )

    target_line_ids = fields.One2many(
        'strategic.revenue.targets.line',
        'target_id',
        string="Revenue Targets"
    )

    ceiling_type_code = fields.Selection(related='ceiling_type.type', store=False)

    target_groups_json = fields.Char(compute='_compute_target_groups_json', store=False)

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
                    "A Revenue Target (%(name)s) already exists for "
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
                    "A Revenue Target (%(name)s) already exists for "
                    "organization %(org)s and budget year %(year)s.",
                    name=duplicate.name,
                    org=rec.segment1.display_name,
                    year=rec.fiscal_year_id.display_name,
                ))

    @api.depends('segment1.is_targeting_central', 'segment1.is_targeting_local')
    def _compute_hide_layer_fields(self):
        for rec in self:
            seg1 = rec.segment1
            central = seg1.is_targeting_central
            local = seg1.is_targeting_local
            # both (or neither) -> show both; otherwise show only the one ticked
            rec.hide_central = bool(local and not central)
            rec.hide_local = bool(central and not local)

    @api.depends('fiscal_year_id')
    def _compute_target_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                year = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)
            if year:
                label_cur = str(year)
                label_p1 = str(year + 1)
                label_p2 = str(year + 2)
            else:
                label_cur, label_p1, label_p2 = _("Current"), _("+1"), _("+2")
            rec.target_groups_json = json.dumps([
                {"label": label_cur, "columns": ["proposed_amount", "current_central_amt", "current_local_amt", "variance_fy"]},
                {"label": label_p1, "columns": ["proposed_amount_plus1", "current_central_amt_plus1", "current_local_amt_plus1", "variance_fy1"]},
                {"label": label_p2, "columns": ["proposed_amount_plus2", "current_central_amt_plus2", "current_local_amt_plus2", "variance_fy2"]},
            ])

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'strategic.revenue.targets'
                ) or _('New')
        return super().create(vals_list)


    def action_fetch_from_strategic_revenue_targets(self):
        self.ensure_one()

        if not self.ceiling_type:
            raise UserError(_("Please select a Ceiling Type before fetching."))

        if not self.segment1:
            raise UserError(_("Please select a Segment 1 (Organization) before fetching."))

        ceiling = self.env['budget.strategic.ceiling'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state','=','approved'),
            ('active','=',True)
        ], limit=1)

        if not ceiling:
            raise UserError(_("No Strategic Ceiling found for the selected Budget Year."))

        type_key = self.ceiling_type.type

        revenue_lines = ceiling.strategic_ceiling_revenue_ids.filtered(
            lambda l: l.ceiling_type == type_key
        )

        if not revenue_lines:
            raise UserError(_(
                "No revenue lines found for ceiling type '%s' in the "
                "Strategic Ceiling."
            ) % self.ceiling_type.name)

        line_vals = []

        # Centrally Managed Revenue: fetch directly from the revenue line's
        # planned/projected amounts (no L2 drill-down).
        if type_key == 'centrally_managed':
            for rev in revenue_lines:
                vals = {
                    'segment1': self.segment1.id,
                    'proposed_amount': rev.planned_amount,
                    'current_central_amt':rev.planned_amount,
                    'proposed_amount_plus1': rev.plus_1_projected_amount,
                    'current_central_amt_plus1': rev.plus_1_projected_amount,
                    'proposed_amount_plus2': rev.plus_2_projected_amount,
                    'current_central_amt_plus2': rev.plus_2_projected_amount,
                }
                if type_key == 'centrally_managed':
                    vals['current_central_amt'] = rev.planned_amount
                line_vals.append((0, 0, vals))

        else:
            # Tax / Non-Tax: fetch from the L2 model lines.
            for rev in revenue_lines:
                l2 = rev.l2_id
                if not l2:
                    continue

                current_line = l2.l2_line_ids.filtered(
                    lambda l: l.segment1 == self.segment1
                )
                plus1_line = l2.l2_line_plus1_ids.filtered(
                    lambda l: l.segment1 == self.segment1
                )
                plus2_line = l2.l2_line_plus2_ids.filtered(
                    lambda l: l.segment1 == self.segment1
                )

                if current_line or plus1_line or plus2_line:
                    line_vals.append((0, 0, {
                        'segment1': self.segment1.id,
                        'proposed_amount': sum(current_line.mapped('proposed_amount')),
                        'proposed_amount_plus1': sum(plus1_line.mapped('proposed_amount')),
                        'proposed_amount_plus2': sum(plus2_line.mapped('proposed_amount')),
                    }))

        if not line_vals:
            raise UserError(_(
                "No matching L2 lines found for Segment 1 '%(segment)s' "
                "under ceiling type '%(ceiling)s'.",
                segment=self.segment1.display_name,
                ceiling=self.ceiling_type.name,
            ))

        self.target_line_ids = [(5, 0, 0)] + line_vals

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
                    user, allowed_field, self.env['account.analytic.account']
                )
                allowed_ids = allowed_values.ids
                restrict = f"('id','child_of',{allowed_ids})," if allowed_ids else ""
                node.set(
                    "domain",
                    f"[{restrict}('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False),"
                    f"('own_revenue_targets','=',True)]"
                )
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res


class StrategicRevenueTargetLine(models.Model):
    _name = 'strategic.revenue.targets.line'
    _description = 'Strategic Revenue Target Line'

    target_id = fields.Many2one(
        'strategic.revenue.targets',
        string="Revenue Target",
        ondelete='cascade'
    )
    company_id = fields.Many2one(
        'res.company',
        related='target_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)

    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Segment 1",
        domain="[('parent_id', '=', False)]"
    )
    proposed_amount = fields.Monetary(string="Proposed Amount")
    current_central_amt = fields.Monetary(string="Central")
    current_local_amt = fields.Monetary(string="Local")

    proposed_amount_plus1 = fields.Monetary(string="Proposed Amount")
    current_central_amt_plus1 = fields.Monetary(string="Central FY1")
    current_local_amt_plus1 = fields.Monetary(string="Local FY1")

    proposed_amount_plus2 = fields.Monetary(string="Proposed Amount")
    current_central_amt_plus2 = fields.Monetary(string="Central FY2")
    current_local_amt_plus2 = fields.Monetary(string="Local FY2")

    # Line variance = proposed - (central + local), per year.
    variance_fy = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_line_variance', store=True, readonly=True)
    variance_fy1 = fields.Monetary(
        string="Variance FY1", currency_field='currency_id',
        compute='_compute_line_variance', store=True, readonly=True)
    variance_fy2 = fields.Monetary(
        string="Variance FY2", currency_field='currency_id',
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
            if (
                line.current_central_amt + line.current_local_amt
                > line.proposed_amount
            ):
                raise ValidationError(_(
                    "For %s, Central + Local amount cannot exceed the Proposed Amount."
                ) % (line.segment1.display_name or 'the selected segment'))

            if (
                line.current_central_amt_plus1 + line.current_local_amt_plus1
                > line.proposed_amount_plus1
            ):
                raise ValidationError(_(
                    "For %s, Central + Local amount for FY+1 "
                    "cannot exceed the Proposed Amount."
                ) % (line.segment1.display_name or 'the selected segment'))

            if (
                line.current_central_amt_plus2 + line.current_local_amt_plus2
                > line.proposed_amount_plus2
            ):
                raise ValidationError(_(
                    "For %s, Central + Local amount for FY+2 "
                    "cannot exceed the Proposed Amount."
                ) % (line.segment1.display_name or 'the selected segment'))