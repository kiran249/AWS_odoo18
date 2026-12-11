import json
import calendar
from datetime import date, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class CashLimitAdjustment(models.Model):
    _name = 'cash.limit.adjustment'
    _description = 'Cash Limit Adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin']
    _order = 'name desc'


    name = fields.Char(
        string='Reference',
        readonly=True,
        copy=False,
        default='New',
        tracking=True,
    )
    
     # ─────────────────────────────────────────────
    # Tier  (drives segment1 domain + MCP lookup)
    # ─────────────────────────────────────────────
    tier = fields.Selection([
        ('tier1', 'Tier 1'),
        ('tier2', 'Tier 2'),
    ], string='Tier', required=True, tracking=True)

    # ─────────────────────────────────────────────
    # Core selection fields
    # ─────────────────────────────────────────────
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organisation',
        required=True,
        tracking=True,
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        store=False,
    )

    release_plan_id = fields.Many2one(
        'cash.limit.release.plan',
        string='Cash Limit Release',
        required=True,
        domain="[('state', '=', 'approved'), ('segment1', '=', segment1), ('month_selection', '=', month_selection)]",
        tracking=True,
    )
    
    monthly_cash_plan_id = fields.Many2one(
        'monthly.cash.plan',
        string='Monthly Cash Plan',
        store=True,
        readonly=True,
    )

    monthly_planned_amount = fields.Monetary(
        string='Monthly Plan Amount',
        related='release_plan_id.monthly_planned_amount',
        store=True,
        readonly=True,
        help='Total amount planned for the selected organisation and month.',
    )

    company_id = fields.Many2one(
        related='release_plan_id.company_id',
        store=True,
        readonly=True,
    )

    currency_id = fields.Many2one(
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    
    # ─────────────────────────────────────────────
    # Computed Amounts
    # ─────────────────────────────────────────────
    original_available_balance = fields.Monetary(
        string='Original Available Balance',
        compute='_compute_original_balance',
        store=True,
        readonly=True,
        help="Live available balance from the Cash Limit Release. Updates dynamically until the adjustment is approved or rejected."
    )
    
    adjustment_type = fields.Selection([
        ('increase', 'Increase'),
        ('decrease', 'Decrease')
    ], string='Adjustment Type', required=True, tracking=True)
    
    adjustment_amount = fields.Monetary(
        string='Adjustment Amount',
        required=True,
        tracking=True,
        help='Amount to be added to or deducted from the available balance.',
    )

    current_available_balance = fields.Monetary(
        string='Current Available Balance',
        compute='_compute_current_balance',
        store=True,
        readonly=True,
        help="The available balance dynamically calculated based on the Original Available Balance and the Adjustment Amount."
    )
    
    adjustment_requested_date = fields.Date(
        string='Adjustment Requested Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    
    justification = fields.Text(
        string='Justification',
        required=True,
        tracking=True,
    )
    
    state = fields.Selection([
        ('draft',            'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved',         'Approved'),
        ('cancelled',        'Cancelled'),
    ], string='Status', default='draft', tracking=True)


    month_selection = fields.Selection(
        selection='_get_month_selection',
        string='Month',
        required=True,
        tracking=True,
    )

    unreleased_amount = fields.Monetary(
        string='Unreleased Amount',
        compute='_compute_unreleased_amount',
        store=True,
        readonly=True,
    )
 
    @api.depends('release_plan_id', 'release_plan_id.weekly_balance', 'state')
    def _compute_original_balance(self):
        for rec in self:
            if not rec.release_plan_id:
                rec.original_available_balance = 0.0
            elif rec.state in ['draft', 'pending_approval']:
                # Dynamically fetch the current balance while in draft/pending_approval
                rec.original_available_balance = rec.release_plan_id.weekly_balance
            # If state is approved or rejected, the balance stays frozen as it was at the time of action
 
    @api.depends('release_plan_id', 'release_plan_id.variance_amount', 'state')
    def _compute_unreleased_amount(self):
        for rec in self:
            if not rec.release_plan_id:
                rec.unreleased_amount = 0.0
            elif rec.state in ['draft', 'pending_approval']:
                rec.unreleased_amount = rec.release_plan_id.variance_amount
            # If state is approved or rejected, the unreleased amount stays frozen


    @api.model
    def _get_month_selection(self):
        """See monthly.cash.plan._get_month_selection for why this must
        always return all 12 months regardless of quarter/context."""
        return [(str(m), calendar.month_name[m]) for m in range(1, 13)]

    @api.onchange('month_selection', 'segment1', 'fiscal_year_id', 'tier')
    def _onchange_resolve_mcp(self):
        for rec in self:
            rec.monthly_cash_plan_id = False
            if not (rec.fiscal_year_id and rec.segment1 and rec.tier and rec.month_selection):
                continue
            plan = self.env['monthly.cash.plan'].search([
                ('fiscal_year_id',  '=', rec.fiscal_year_id.id),
                ('segment1',        '=', rec.segment1.id),
                ('month_selection', '=', rec.month_selection),
                ('tier',            '=', rec.tier),
                ('state',           '=', 'approved'),
                ('company_id',      '=', rec.company_id.id if rec.company_id else self.env.company.id),
            ], limit=1)
            rec.monthly_cash_plan_id = plan or False
            
            # Also auto-resolve release_plan_id if possible
            rec.release_plan_id = False
            release_plan = self.env['cash.limit.release.plan'].search([
                ('state', '=', 'approved'),
                ('segment1', '=', rec.segment1.id),
                ('month_selection', '=', rec.month_selection),
                ('tier', '=', rec.tier),
            ], limit=1)
            rec.release_plan_id = release_plan or False

    @api.onchange('month_selection', 'fiscal_year_id')
    def _onchange_validate_month_selection(self):
        if not self.month_selection or not self.fiscal_year_id:
            return
            
        allowed_months = self.env['cash.limit.release.plan']._get_allowed_cal_months(self.fiscal_year_id)
        
        cal_month = int(self.month_selection)
        if cal_month not in allowed_months:
            month_names = [calendar.month_name[m] for m in allowed_months]
            self.month_selection = False
            return {
                'warning': {
                    'title': _('Invalid Month'),
                    'message': _(
                        "Only the following months can be adjusted right now:\n\n%s."
                    ) % ', '.join(month_names),
                }
            }


    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('cash.limit.adjustment') or 'New'
        return super().create(vals_list)


    @api.depends('original_available_balance', 'adjustment_amount', 'adjustment_type')
    def _compute_current_balance(self):
        for rec in self:
            if rec.adjustment_type == 'increase':
                rec.current_available_balance = rec.original_available_balance + rec.adjustment_amount
            else:
                rec.current_available_balance = rec.original_available_balance - rec.adjustment_amount

    def _check_amount_values(self):
        """Shared validation for adjustment amounts. Called explicitly from
        request_validation() at submission time, and defensively from the
        draft/pending constrains below. Never call this unscoped against
        approved/cancelled records — release_plan variance can legitimately
        drift after approval and would break module load on old data."""
        for rec in self:
            if rec.adjustment_amount <= 0:
                raise ValidationError(_("Adjustment Amount must be greater than zero."))

            if rec.adjustment_type == 'decrease' and rec.current_available_balance < 0:
                raise ValidationError(_("Current available balance cannot be negative after a decrease."))

            if rec.adjustment_type == 'increase' and rec.adjustment_amount > rec.unreleased_amount:
                raise ValidationError(_(
                    "Adjustment amount cannot exceed the unreleased balance of the monthly cash plan.\n"
                    "Requested: %s\nUnreleased: %s"
                ) % (rec.adjustment_amount, rec.unreleased_amount))


    @api.constrains('release_plan_id')
    def _check_latest_release_plan(self):
        for rec in self:
            if rec.release_plan_id:
                newer_plan = self.env['cash.limit.release.plan'].search([
                    ('segment1', '=', rec.segment1.id),
                    ('tier', '=', rec.tier),
                    ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                    ('month_selection', '=', rec.month_selection),
                    ('state', '=', 'approved'),
                    ('date_from', '>', rec.release_plan_id.date_from),
                ], limit=1)
                
                if newer_plan:
                    raise ValidationError(_(
                        "You can only adjust the most recently approved Cash Limit Release Plan.\n"
                        "A newer release plan (%s) already exists for this period. Please adjust that one instead."
                    ) % newer_plan.name)

    
    # ─────────────────────────────────────────────
    # Computed domain helpers
    # ─────────────────────────────────────────────
    @api.depends('tier')
    def _compute_segment1_domain(self):
        for rec in self:
            domain = [
                ('block_entries', '=', False),
                ('plan_id.segments', '=', 'segment1'),
            ]
            if rec.tier == 'tier1':
                domain.append(('tier_type_id.tier', '=', '1'))
            elif rec.tier == 'tier2':
                domain.append(('tier_type_id.tier', '=', '2'))
            rec.segment1_domain = json.dumps(domain)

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


                if field_name == 'segment1_domain':
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set('column_invisible', '1')
                    node.set('invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set('string', plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    pass

                else:
                    allowed_field  = f'allowed_{field_name}_ids'
                    allowed_values = getattr(
                        user, allowed_field, self.env['account.analytic.account']
                    )
                    allowed_ids = allowed_values.ids
                    if allowed_ids:
                        node.set(
                            'domain',
                            f"[('id','child_of',{allowed_ids}),"
                            f"('block_entries','=',False)]",
                        )
                    else:
                        node.set(
                            'domain',
                            f"[('plan_id','=',{plan.id}),"
                            f"('block_entries','=',False)]",
                        )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        list_meta = res['views'].get('list')
        if list_meta and list_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(list_meta['arch'].encode('utf-8'))
                company = self.env.company
                for btn in tree_arch.xpath('//header/button'):
                    btn_name = btn.get('name')
                    if btn_name == 'action_payment_validate_tier' and company.mass_validate_label:
                        btn.set('string', company.mass_validate_label)
                    elif btn_name == 'action_payment_reject_tier' and company.mass_reject_label:
                        btn.set('string', company.mass_reject_label)
                list_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')
            except Exception:
                pass

        return res
    # ─────────────────────────────────────────────
    # Standard Actions
    # ─────────────────────────────────────────────
    def write(self, vals):
        state_changed = 'state' in vals
        old_states = {rec.id: rec.state for rec in self}
        
        res = super().write(vals)
        
        if state_changed and vals['state'] == 'approved':
            for rec in self:
                if old_states.get(rec.id) != 'approved':
                    rec.message_post(body=_("Cash Limit Adjustment of %s approved.") % rec.adjustment_amount)
                    
        return res


    # def unlink(self):
    #     for rec in self:
    #         if rec.state not in ['draft', 'cancelled']:
    #             raise ValidationError(_("You cannot delete a Cash Limit Adjustment that is pending or approved. Please cancel it instead."))
    #     return super(CashLimitAdjustment, self).unlink()
