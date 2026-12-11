from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools import float_compare
from lxml import etree
import json
from collections import defaultdict
from datetime import date



class BorrowingLimit(models.Model):
    _name = 'borrowing.limit'
    _description = 'Borrowing Limit'
    _inherit = ["mail.thread", "mail.activity.mixin","auth.document.mixin"]
    _order = 'fiscal_year_id desc, name'

    name = fields.Char(
        string='Name',
        compute='_compute_name',
        store=True,
        readonly=True,
        tracking=True,
        help='Automatically generated from the fiscal year.',
    )
    fiscal_year_id = fields.Many2one(
        comodel_name='account.fiscal.year',
        string='Fiscal Year',
        required=True,
        ondelete='restrict',
        tracking=True,
        index=True,
        help='The fiscal year this borrowing limit applies to.',
        domain="[('state', '=', 'open')]",
    )
    exchange_rate_date = fields.Date(
        string='Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        help='Date used to determine the exchange rate to base currency.',
    )
    company_currency_id = fields.Many2one(
        comodel_name='res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    base_borrowing_limit = fields.Monetary(
        string='Borrowing Limit(Lak)',
        currency_field='company_currency_id',
        compute='_compute_borrowing_limit',
        store=True,
        readonly=True,
        tracking=True,
        help='Total borrowing limit converted to the company base currency.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)
    notes = fields.Html(
        string='Notes',
        help='Additional notes or remarks for this borrowing limit.',
    )
    skip_current_fy_check = fields.Boolean(
        string='Allow Other Fiscal Year',
        default=False,
        tracking=True,
        copy=False,
        help="Tick to enter this borrowing limit for a fiscal year other than "
             "the current one (e.g. the next year in advance). "
             "Left unticked, only the current fiscal year is accepted.",
    )

    # ── Computed ─────────────────────────────────────────────────────────────
    fiscal_year_date_from = fields.Date(
        string='Fiscal Year Start',
        related='fiscal_year_id.date_from',
        store=True,
    )
    fiscal_year_date_to = fields.Date(
        string='Fiscal Year End',
        related='fiscal_year_id.date_to',
        store=True,
    )

    line_ids = fields.One2many(
        'borrowing.limit.line',
        'borrowing_limit_id',
        string='Limit Lines'
    )

    # ── Constraints ──────────────────────────────────────────────────────────
    # Removed the blanket SQL unique constraint (fiscal_year_id, company_id) —
    # it blocked re-creating a limit even when the prior record was cancelled.
    # Replaced with a Python constraint scoped to active ("draft") records only.

    @api.depends('fiscal_year_id')
    def _compute_name(self):
        for rec in self:
            if rec.fiscal_year_id:
                rec.name = _('Borrowing Limit - %s') % rec.fiscal_year_id.name
            else:
                rec.name = _('New Borrowing Limit')


    @api.constrains('base_borrowing_limit')
    def _check_borrowing_limit_positive(self):
        for rec in self:
            rounding = (rec.company_currency_id or rec.company_id.currency_id).rounding
            if float_compare(rec.base_borrowing_limit, 0.0, precision_rounding=rounding) <= 0:
                raise ValidationError(
                    _('The Borrowing Limit must be a positive, non-zero amount. '
                      'Add at least one line with an amount greater than zero.')
                )

    @api.onchange('fiscal_year_id', 'skip_current_fy_check')
    def _onchange_fiscal_year_id_current(self):
        fy = self.fiscal_year_id
        today = fields.Date.context_today(self)
        if self.skip_current_fy_check:
            return
        if fy and not (fy.date_from <= today <= fy.date_to):
            self.fiscal_year_id = False
            return {'warning': {
                'title': _('Not the current fiscal year'),
                'message': _(
                    "Fiscal Year %(fy)s (%(start)s to %(end)s) is not the current fiscal "
                    "year. A borrowing limit can be entered only for the current fiscal year."
                ) % {'fy': fy.name, 'start': fy.date_from, 'end': fy.date_to},
            }}

    @api.constrains('fiscal_year_id', 'skip_current_fy_check')
    def _check_current_fiscal_year(self):
        """A borrowing limit is entered for the current fiscal year only,
        unless Allow Other Fiscal Year (Notes tab) is ticked. Checked when
        the fiscal year or the flag is set, so existing limits of past years
        stay as they are."""
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.skip_current_fy_check:
                continue
            fy = rec.fiscal_year_id
            if fy and not (fy.date_from <= today <= fy.date_to):
                raise ValidationError(_(
                    "Fiscal Year %(fy)s (%(start)s to %(end)s) is not the current fiscal "
                    "year. A borrowing limit can be entered only for the current fiscal year."
                ) % {'fy': fy.name, 'start': fy.date_from, 'end': fy.date_to})

    @api.constrains('fiscal_year_id', 'company_id', 'state')
    def _check_duplicate_active_limit(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            duplicate = self.search([
                ('id', '!=', rec.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('company_id', '=', rec.company_id.id),
                ('state', '=', 'draft'),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    _('An active borrowing limit already exists for fiscal year %s. '
                      'Only one active borrowing limit is permitted per fiscal year.')
                    % rec.fiscal_year_id.name
                )


    @api.depends('line_ids.base_limit_amount')
    def _compute_borrowing_limit(self):
        for rec in self:
            rec.base_borrowing_limit = sum(rec.line_ids.mapped('base_limit_amount'))
    
    def unlink(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only Borrowing Limits in Draft status can be deleted."))
        return super().unlink()

    # ── Name ─────────────────────────────────────────────────────────────────
    def name_get(self):
        result = []
        for rec in self:
            display = f"{rec.name} ({rec.fiscal_year_id.name})" if rec.fiscal_year_id else rec.name
            result.append((rec.id, display))
        return result
    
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
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath('//field'):
                field_name = node.get('name')

                if not field_name or not field_name.startswith('segment'):
                    continue

                # ---------------------------------------------------------
                # Find the analytic plan mapped to this segment
                # ---------------------------------------------------------
                analytic_plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)],
                    limit=1
                )

                # ---------------------------------------------------------
                # SOURCE OF FUND = SEGMENT 1
                # Always keep Source of Fund visible
                # ---------------------------------------------------------
                if field_name == 'segment1':

                    if analytic_plan:
                        node.set(
                            'string',
                            analytic_plan.name or 'Source of Fund'
                        )

                    # Domain for Source of Fund
                    allowed_field = 'allowed_segment1_ids'

                    allowed_values = getattr(
                        user,
                        allowed_field,
                        self.env['account.analytic.account']
                    )

                    allowed_ids = allowed_values.ids

                    if allowed_ids:
                        node.set(
                            'domain',
                            f"[('id','child_of',{allowed_ids}),"
                            f"('block_entries','=',False)]"
                        )
                    elif analytic_plan:
                        node.set(
                            'domain',
                            f"[('plan_id','=',{analytic_plan.id}),"
                            f"('block_entries','=',False)]"
                        )

                    continue

                # ---------------------------------------------------------
                # SEGMENT 2 - SEGMENT 10
                # Hide if the corresponding analytic plan is not enabled
                # for the company.
                # ---------------------------------------------------------
                if (
                    not analytic_plan
                    or analytic_plan not in company_allowed_plans
                ):
                    node.set('column_invisible', '1')
                    node.set('invisible', '1')

                    try:
                        modifiers = json.loads(
                            node.get('modifiers') or '{}'
                        )
                    except Exception:
                        modifiers = {}

                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True

                    node.set(
                        'modifiers',
                        json.dumps(modifiers)
                    )

                    continue

                # ---------------------------------------------------------
                # Rename field according to analytic plan
                # ---------------------------------------------------------
                node.set(
                    'string',
                    analytic_plan.name or field_name.capitalize()
                )

                # ---------------------------------------------------------
                # List view only: keep segments 2-10 out of the default
                # column set, but let users re-enable them via the column
                # selector (gear icon) instead of hiding them outright.
                # ---------------------------------------------------------
                if view_type == 'list':
                    node.set('optional', 'hide')

                # ---------------------------------------------------------
                # Dynamic domain
                # ---------------------------------------------------------
                allowed_field = f'allowed_{field_name}_ids'

                allowed_values = getattr(
                    user,
                    allowed_field,
                    self.env['account.analytic.account']
                )

                allowed_ids = allowed_values.ids

                if allowed_ids:
                    node.set(
                        'domain',
                        f"[('id','child_of',{allowed_ids}),"
                        f"('block_entries','=',False)]"
                    )
                else:
                    node.set(
                        'domain',
                        f"[('plan_id','=',{analytic_plan.id}),"
                        f"('block_entries','=',False)]"
                    )

            view_meta['arch'] = etree.tostring(
                arch,
                encoding='unicode'
            )

        return res


class BorrowingLimitLine(models.Model):
    _name = 'borrowing.limit.line'
    _description = 'Borrowing Limit Line'
    _order = 'sequence, id'

    borrowing_limit_id = fields.Many2one(
        'borrowing.limit',
        string='Borrowing Limit',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='borrowing_limit_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    company_currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        related='borrowing_limit_id.fiscal_year_id',
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)

    segment1  = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2  = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3  = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4  = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5  = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6  = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7  = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8  = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9  = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')


    limit_amount = fields.Monetary(string='Borrowing Limit(Foreign currency)', currency_field='currency_id', required=True)
    base_limit_amount = fields.Monetary(
        string='Borrowing Limit(Lak)',
        currency_field='company_currency_id',
        compute='_compute_base_amount',
        inverse='_inverse_base_amount',
        store=True,
    )
    exchange_rate = fields.Float(
        string='Exchange Rate',
        compute='_compute_exchange_rate',
        digits=(12, 6),
        readonly=True,
    )

    @api.constrains('segment2', 'limit_amount')
    def _check_source_of_fund(self):
        """Source of Fund (Segment 2) is mandatory on every line, when its
        analytic plan is used by the company."""
        plan = self.env['account.analytic.plan'].search([('segments', '=', 'segment2')], limit=1)
        for line in self:
            if (not line.segment2 and plan
                    and plan in line.company_id.allowed_analytic_plan_ids):
                raise ValidationError(_(
                    "%s is mandatory on every borrowing limit line."
                ) % (plan.name or _('Source of Fund')))

    @api.constrains('limit_amount')
    def _check_limit_amount_positive(self):
        for line in self:
            rounding = (line.currency_id or line.company_currency_id).rounding
            if float_compare(line.limit_amount, 0.0, precision_rounding=rounding) <= 0:
                raise ValidationError(
                    _('Each borrowing limit line must have a positive, non-zero amount '
                      '(found %(amount)s %(currency)s).')
                    % {'currency': line.currency_id.name or '', 'amount': line.limit_amount}
                )

    @api.depends('currency_id', 'company_currency_id', 'borrowing_limit_id.exchange_rate_date')
    def _compute_exchange_rate(self):
        for line in self:
            if line.currency_id and line.company_currency_id:
                date = line.borrowing_limit_id.exchange_rate_date or fields.Date.context_today(line)
                line.exchange_rate = self.env['res.currency']._get_conversion_rate(
                    line.currency_id, 
                    line.company_currency_id, 
                    line.company_id, 
                    date
                )
            else:
                line.exchange_rate = 1.0

    @api.depends('limit_amount', 'currency_id', 'company_currency_id', 'borrowing_limit_id.exchange_rate_date')
    def _compute_base_amount(self):
        for line in self:
            if line.currency_id and line.company_currency_id and line.limit_amount:
                date = line.borrowing_limit_id.exchange_rate_date or fields.Date.context_today(line)
                line.base_limit_amount = line.currency_id._convert(
                    line.limit_amount,
                    line.company_currency_id,
                    line.company_id,
                    date
                )
            else:
                line.base_limit_amount = 0.0

    def _inverse_base_amount(self):
        for line in self:
            if line.currency_id and line.company_currency_id:
                date = line.borrowing_limit_id.exchange_rate_date or fields.Date.context_today(line)
                # Convert backward from base currency to the line's specific currency
                line.limit_amount = line.company_currency_id._convert(
                    line.base_limit_amount,
                    line.currency_id,
                    line.company_id,
                    date
                )

