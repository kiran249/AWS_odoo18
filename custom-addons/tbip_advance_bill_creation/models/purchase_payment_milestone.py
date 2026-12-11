from collections import defaultdict
from odoo import api, fields, models,_
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare
import logging
from datetime import timedelta


LEVEL_FIELD = {                     # same as CONTROL_LEVEL_FIELD on account.move
    'group': 'account_chapter_id',
    'sub_group': 'account_sub_chapter_id',
}
# budget statement (information only)
STMT_AMOUNT_FIELDS = {
    1: 'fy_plus_1_approved',        # confirmed from the UI tooltip
    2: 'fy_plus_2_approved',        # ADAPT: verify the FY+2 field name
}
STMT_LINE_PARENT = 'statement_id'   # ADAPT: line -> budget.statement m2o
STMT_LEVEL_FIELD = {                # ADAPT: verify these on the line
    'group': 'account_chapter_id',
    'sub_group': 'account_sub_chapter_id',
}
STMT_ACCOUNT_FIELD = 'account_id'   # ADAPT: used when control level is account

BUDGET_DEPENDS = [
    'purchase_line_id',
    'purchase_line_id.budget_code_id',
] + [f'purchase_line_id.segment{i}' for i in range(1, 11)] + ['schedule_date']

_logger = logging.getLogger(__name__)
class PurchasePaymentMilestone(models.Model):
    _name = "purchase.payment.milestone"
    _description = "Purchase Payment Milestone"
    _order = "schedule_date asc, id asc"

    purchase_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        required=True,
        ondelete='cascade'
    )

    purchase_line_id = fields.Many2one(
    'purchase.order.line',
    string="Purchase Order Line",
    domain="[('order_id','=',purchase_id)]",
    )

    budget_code_id = fields.Many2one(
    related='purchase_line_id.budget_code_id',
    store=True,
    )
    budget_alert = fields.Char(compute='_compute_budget_alert') 

    taxes_id = fields.Many2many(
        "account.tax",
        related="purchase_line_id.taxes_id",
        string="Taxes",
        readonly=True,
    )

    analytic_precision = fields.Integer(
    related='purchase_line_id.analytic_precision',
    readonly=True,
    )

    analytic_distribution = fields.Json(
    related='purchase_line_id.analytic_distribution',
    store=True,
    readonly=True,
    )   

    currency_id = fields.Many2one(
        related='purchase_id.currency_id',
        store=True
    )

    company_id = fields.Many2one(
        related='purchase_id.company_id',
        store=True
    )

    company_currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        readonly=True,
    )

    name = fields.Char(
        string='Milestone',
        translate = True,
        required=True
    )

    schedule_date = fields.Date(
        string='Schedule Date',
        required=True
    )

    percentage = fields.Float(
        string='%'
    )
    
    recoupment_rate = fields.Float(
        string='Recoupment%',
        help="Percentage of the advance payment that will be used (recouped) for this milestone."
    )

    # amount = fields.Monetary(
    #     string='Amount',
    #     currency_field='currency_id'
    # )
    amount = fields.Monetary(
        compute='_compute_percentage_amount',
        store=True,
        readonly=True,
    )

    retention_rate = fields.Float(
        string="Retention %",
        digits=(16, 2)
    )


    retention_amount = fields.Monetary(
        string='Retention Amount',
        currency_field='currency_id',
        compute='_compute_retention_amount',
        store=True
    )

    payable_amount = fields.Monetary(
        string='Payable Amount',
        currency_field='currency_id',
        compute='_compute_amounts',
        store=True
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending'),
        ('paid', 'Paid'),
    ], string='Status', default='draft')

    available_product_ids = fields.Many2many(
    'product.product',
    compute='_compute_available_product_ids'
    )
    
    product_ids = fields.Many2many(
        'product.product',
        string='Products',
        domain="[('id', 'in', available_product_ids)]"
    )
    bill_ids = fields.One2many(
        'account.move',
        'milestone_id',
        string="Bills"
    )

    analytic_line_id = fields.Many2one(
    'account.analytic.line',
    string='Analytic Line',
    copy=False,
    readonly=True,
    )

    budget_line_id = fields.Many2one(
    'budget.lines',
    compute='_compute_budget_balance',
    store=True,
    )

    budget_balance = fields.Monetary(
        compute='_compute_budget_balance',
        currency_field='company_currency_id',
        store=True,
    )
    budget_statement_line_id = fields.Many2one(
        'budget.statement.expenditure.line',
        string='Budget Statement Line',
        compute='_compute_budget_balance',
        store=True,
    )
    budget_source = fields.Selection(
        [('allocated', 'Allocated Budget'),
         ('statement', 'Budget Statement (FY+1 / FY+2 Approved)')],
        compute='_compute_budget_balance',
        store=True,
    )

    required_completion_certificate = fields.Boolean(
        string="Completion Certificate Required"
    )

    is_milestone_achieved = fields.Boolean(
        string="Milestone Achieved"
    )

    # ------------------------------------------------------------------
    # Revision (tbip_revision) - only for milestones of a contract revision.
    # Milestones without an origin are not affected by anything below.
    # ------------------------------------------------------------------
    origin_milestone_id = fields.Many2one(
        'purchase.payment.milestone', string='Revised From',
        readonly=True, copy=False,
        help="Milestone of the previous contract version this one was copied "
             "from by a revision. Its bills are moved here.")

    # Fields a revision copy must not carry over (tbip_revision force-copies
    # every stored field, including the bills One2many).
    _REVISION_SKIP_FIELDS = (
        'bill_ids', 'analytic_line_id', 'state', 'committed_amount',
        'billed_amount', 'payable_amount', 'remaining_milestone_balance',
        'budget_line_id', 'budget_balance', 'budget_statement_line_id',
        'budget_source', 'amount_company',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'bill_ids' in vals or 'billed_amount' in vals:
                self._revision_prepare_copy_vals(vals)
        records = super().create(vals_list)
        for milestone in records.filtered('origin_milestone_id'):
            bills = milestone.origin_milestone_id.bill_ids.filtered(
                lambda b: b.state != 'cancel')
            if bills:
                bills.sudo().with_context(revision_move_bills=True).write(
                    {'milestone_id': milestone.id})
        return records

    def _revision_prepare_copy_vals(self, vals):
        """Revision copy of a milestone: drop what belongs to the old version,
        link it to the milestone it was copied from and point it at the new
        contract's order line."""
        for fname in self._REVISION_SKIP_FIELDS:
            vals.pop(fname, None)
        order = self.env['purchase.order'].browse(vals.get('purchase_id'))
        previous = order._revision_previous_version() if order else order
        if not previous:
            return
        # tbip_revision copies the milestones one by one, in order; skip the
        # old milestones already paired with an earlier copy.
        taken = self.search([
            ('purchase_id', '=', order.id),
            ('origin_milestone_id', '!=', False),
        ]).origin_milestone_id
        new_date = fields.Date.to_date(vals.get('schedule_date')) or False
        origin = (previous.payment_milestone_ids - taken).filtered(
            lambda m: m.name == vals.get('name')
            and (m.schedule_date or False) == new_date)[:1]
        if origin:
            vals['origin_milestone_id'] = origin.id
        old_line = self.env['purchase.order.line'].browse(vals.get('purchase_line_id'))
        if old_line and old_line.order_id != order:
            new_line = order.order_line.filtered(
                lambda l: l.product_id == old_line.product_id
                and l.price_unit == old_line.price_unit)[:1]
            vals['purchase_line_id'] = new_line.id or False

    def _revision_bills(self, posted_only=False):
        """Bills of a revised milestone: its own, plus those still on the
        milestone it was copied from (while the copy is being made)."""
        self.ensure_one()
        bills = self.bill_ids | self.origin_milestone_id.bill_ids
        return bills.filtered(
            lambda b: b.move_type == 'in_invoice'
            and (b.state == 'posted' if posted_only else b.state != 'cancel'))

    def _revision_billed_base(self, posted_only=True):
        """Pre-tax amount billed on a revised milestone (same basis as the
        milestone amount and its commitment). Posted only: the part whose
        commitment bills already turned into an obligation."""
        self.ensure_one()
        if not self.origin_milestone_id:
            return 0.0
        total = 0.0
        for bill in self._revision_bills(posted_only=posted_only):
            base = sum(abs(l.price_subtotal) for l in bill.invoice_line_ids
                       if l.purchase_line_id
                       and l.display_type not in ('line_section', 'line_note'))
            total += self._convert_to_milestone_currency(bill, base)
        return total

    @api.constrains('amount', 'origin_milestone_id')
    def _check_revision_amount_not_below_billed(self):
        for milestone in self.filtered('origin_milestone_id'):
            # every non-cancelled bill, before tax (the milestone amount is too)
            billed = milestone._revision_billed_base(posted_only=False)
            currency = milestone.currency_id
            if billed and float_compare(milestone.amount, billed,
                                        precision_rounding=currency.rounding) < 0:
                raise ValidationError(_(
                    "Milestone %(milestone)s: the amount (%(amount)s) cannot be lower "
                    "than what is already billed on it (%(billed)s).",
                    milestone=milestone.display_name,
                    amount=currency.format(milestone.amount),
                    billed=currency.format(billed)))

    committed_amount = fields.Monetary(compute='_compute_amounts', store=True,
                                       currency_field='currency_id')
    
    billed_amount = fields.Monetary(compute='_compute_amounts', store=True,
                                    currency_field='currency_id')
    
    payable_amount = fields.Monetary(compute='_compute_amounts', store=True,
                                     currency_field='currency_id')
    
    remaining_milestone_balance = fields.Monetary(compute='_compute_amounts', store=True,
                                                  currency_field='currency_id')
    amount_company = fields.Monetary(
    string='Amount (Company Currency)', compute='_compute_amount_company',
    store=True, currency_field='company_currency_id')

    @api.depends('amount', 'currency_id', 'purchase_id.date_order')
    def _compute_amount_company(self):
        for rec in self:
            rec.amount_company = (
                rec.purchase_id._to_company_currency(rec.amount) if rec.purchase_id else rec.amount)
    

    @api.onchange('amount') 
    def _onchange_amount(self):
        for milestone in self:
            if milestone.amount:
                milestone.remaining_milestone_balance = milestone.amount

    def _convert_to_milestone_currency(self, bill, amount):
        """Convert an amount from the bill's currency to the milestone's currency."""
        self.ensure_one()
        if bill.currency_id == self.currency_id:
            return amount
        return bill.currency_id._convert(
            amount,
            self.currency_id,
            bill.company_id,
            bill.invoice_date or fields.Date.context_today(self),
        )

    def _get_committed_amount(self, excluded_bills=None):
        """Total of all non-cancelled vendor bills (draft to posted) linked to
        this milestone, optionally leaving out some bills."""
        self.ensure_one()
        excluded_bills = excluded_bills or self.env['account.move']
        active_bills = self.bill_ids.filtered(
            lambda bill: bill.move_type == 'in_invoice'
            and bill.state != 'cancel'
            and bill not in excluded_bills
        )
        return sum(
            self._convert_to_milestone_currency(bill, bill.amount_total)
            for bill in active_bills
        )

    @api.depends(
        'amount', 'currency_id',
        'bill_ids.state', 'bill_ids.move_type',
        'bill_ids.amount_total', 'bill_ids.amount_residual',
        'bill_ids.payment_state', 'bill_ids.currency_id',
        'bill_ids.invoice_date',
    )
    def _compute_amounts(self):
        for milestone in self:
            posted_bills = milestone.bill_ids.filtered(
                lambda bill: bill.move_type == 'in_invoice' and bill.state == 'posted'
            )

            committed_amount = milestone._get_committed_amount()
            billed_amount = sum(
                milestone._convert_to_milestone_currency(bill, bill.amount_total)
                for bill in posted_bills
            )
            residual_amount = sum(
                milestone._convert_to_milestone_currency(bill, bill.amount_residual)
                for bill in posted_bills
            )

            milestone.committed_amount = committed_amount
            milestone.billed_amount = billed_amount
            milestone.payable_amount = billed_amount - residual_amount  # amount already paid
            milestone.remaining_milestone_balance = max(milestone.amount - committed_amount, 0.0)

            # State follows posted bills only
            if billed_amount <= 0:
                milestone.state = 'draft'
            elif milestone.amount - billed_amount > 0:
                milestone.state = 'pending'
            else:
                milestone.state = 'paid'


    @api.onchange('purchase_line_id')
    def _onchange_purchase_line_id(self):
        for rec in self:
            rec.product_ids = (
                [(6, 0, [rec.purchase_line_id.product_id.id])]
                if rec.purchase_line_id
                else [(5, 0, 0)]
        ) 

      # ------------------------------------------------------------------
    def _match_budget(self, index_cache=None):
        """Match against allocated budget with org + account hierarchy.
        Returns None when no budget check applies, else a dict."""
        self.ensure_one()
        company = self.purchase_id.company_id
        control_level = company.control_level
        if not company.enable_budget_control or not control_level:
            return None
        po_line = self.purchase_line_id
        account = po_line.budget_code_id
        if not (po_line and account and self.schedule_date):
            return None

        plans = po_line._configured_segment_plans()
        if any(p.default_applicability == 'mandatory' and not po_line[p.segments]
               for p in plans):
            return None

        if control_level == 'group':
            account_key = account.chapter_group_id.id
        elif control_level == 'sub_group':
            account_key = account.account_chapter_id.id
        else:
            account_key = account.id
        if not account_key:
            return None

        budget_date = fields.Date.to_date(self.schedule_date)
        analytic_ids = frozenset(
            po_line[f'segment{i}'].id for i in range(1, 11) if po_line[f'segment{i}']
        )

        Move = self.env['account.move']          # reuse its helpers
        cache = index_cache if index_cache is not None else {}
        key = (budget_date, control_level)
        if key not in cache:
            budget_lines = self.env['budget.lines'].search([
                ('date_from', '<=', budget_date),
                ('date_to', '>=', budget_date),
                ('budget_id.state', '=', 'approved'),
            ])
            cache[key] = Move._index_budget_lines(
                budget_lines, LEVEL_FIELD.get(control_level, 'account_id'))
        index = cache[key]

        lines, _org, _acc = Move._find_matching_budget_lines(
            index, control_level, account, account_key, analytic_ids,
        )
        return {
            'lines': lines,
            'year_allocated': bool(index),     # any allocation for that date/level
            'company': company,
            'date': budget_date,
            'account': account,
            'account_key': account_key,
            'control_level': control_level,
            'analytic_ids': analytic_ids,
        }

    @api.model
    def _index_by_segments(self, records, field_name):
        """account.move._index_budget_lines mixes with budget.lines, so it
        cannot index statement lines; this one is model agnostic."""
        index = {}
        empty = records.browse()
        for rec in records:
            value = rec[field_name]
            if not value:
                continue
            seg_ids = frozenset(
                rec[f'segment{i}'].id for i in range(1, 11)
                if f'segment{i}' in rec._fields and rec[f'segment{i}']
            )
            k = (value.id, seg_ids)
            index[k] = index.get(k, empty) | rec
        return index

    def _get_budget_alert(self):
        """Notice (never a block) for a milestone in a year that has no
        allocated budget yet."""
        self.ensure_one()
        info = self._match_budget()
        if not info or info['lines'] or info['year_allocated']:
            return False

        company = info['company']
        cur = company.currency_id.name
        FiscalYear = self.env['account.fiscal.year'].sudo()
        target_fy = FiscalYear.search([
            ('company_id', 'in', [company.id, False]),
            ('date_from', '<=', info['date']),
            ('date_to', '>=', info['date']),
        ], limit=1)
        if not target_fy:
            return _("No fiscal year is configured for %s and no budget is "
                     "allocated. This milestone is not restricted by budget.") % info['date']

        Move = self.env['account.move']
        StmtLine = self.env['budget.statement.expenditure.line'].sudo()
        field_name = STMT_LEVEL_FIELD.get(info['control_level'], STMT_ACCOUNT_FIELD)
        for offset, amount_field in STMT_AMOUNT_FIELDS.items():
            previous = FiscalYear.search([
                ('company_id', 'in', [company.id, False]),
                ('date_to', '<', target_fy.date_from),
            ], order='date_from desc', limit=offset)
            if len(previous) < offset:
                continue
            base_fy = previous[-1]
            stmt_lines = StmtLine.search([
                (f'{STMT_LINE_PARENT}.fiscal_year_id', '=', base_fy.id),
                (f'{STMT_LINE_PARENT}.state', '=', 'approved'),
            ])
            lines, _org, _acc = Move._find_matching_budget_lines(
                self._index_by_segments(stmt_lines, field_name),
                info['control_level'], info['account'], info['account_key'],
                info['analytic_ids'],
            )
            if lines:
                return _(
                    "No budget is allocated yet for %(fy)s.\n"
                    "Budget statement %(base)s shows %(amount).2f %(cur)s approved "
                    "for FY+%(offset)s.\n"
                    "This is for information only, the milestone is not restricted."
                ) % {
                    'fy': target_fy.display_name,
                    'base': base_fy.display_name,
                    'amount': sum(lines.mapped(amount_field)),
                    'cur': cur,
                    'offset': offset,
                }
        return _("No budget is allocated yet for %s and no budget statement "
                 "was found for this combination. This milestone is not "
                 "restricted by budget.") % target_fy.display_name

    @api.depends(*BUDGET_DEPENDS, 'amount')
    def _compute_budget_alert(self):
        for milestone in self:
            milestone.budget_alert = milestone._get_budget_alert()

    @api.onchange('schedule_date', 'purchase_line_id', 'amount')
    def _onchange_budget_alert(self):
        for milestone in self:
            message = milestone._get_budget_alert()
            if message:
                return {'warning': {'title': _("Budget Notice"), 'message': message}}

    # ------------------------------------------------------------------
    @api.depends(*BUDGET_DEPENDS)
    def _compute_budget_balance(self):
        index_cache = {}
        for milestone in self:
            milestone.budget_line_id = False
            milestone.budget_balance = 0.0
            info = milestone._match_budget(index_cache)
            if info and info['lines']:
                milestone.budget_line_id = info['lines'][:1]
                milestone.budget_balance = sum(info['lines'].mapped('balance'))

    @api.constrains(
        "amount_company", "budget_line_id", "budget_balance",
        "schedule_date", "purchase_id",
    )
    def _check_budget_balance(self):
        if self.env.registry._init:
            return
        for milestone in self:
            if not milestone.purchase_id or not milestone.schedule_date:
                continue
            # Revision: the replaced version is cancelled and archived; its
            # milestones no longer need budget.
            order = milestone.purchase_id
            if order.state == 'cancel' and 'x_active' in order._fields and not order.x_active:
                continue

            ############################################################
            # Budget Control Enabled?
            ############################################################
            if not milestone.purchase_id.company_id.enable_budget_control:
                continue

            info = milestone._match_budget()
            if not info:
                continue

            lines = info['lines']
            if not lines:
                if info['year_allocated']:
                    # the year is budgeted but not for this combination
                    raise ValidationError(_(
                        "No matching budget line found for this milestone.\n\n"
                        "Budget Code: %(account)s\n"
                        "Schedule Date: %(date)s"
                    ) % {'account': info['account'].display_name, 'date': info['date']})
                continue            # future year: notice only, no restriction

            budget_line = lines[:1]
            balance = sum(lines.mapped('balance'))
            milestones = self.search([
                ("purchase_id", "=", milestone.purchase_id.id),
                ("budget_line_id", "=", budget_line.id),
                ("schedule_date", ">=", budget_line.date_from),
                ("schedule_date", "<=", budget_line.date_to),
            ])
            total_amount = sum(milestones.mapped("amount_company"))
            # Revision: the part already billed is an obligation, not new budget.
            revised_milestones = milestones.filtered('origin_milestone_id')
            for revised in revised_milestones:
                total_amount -= revised.purchase_id._to_company_currency(
                    revised._revision_billed_base())
            currency = milestone.company_currency_id
            # Revision with nothing left to commit in this period (all billed):
            # no new budget is needed, whatever the balance.
            if revised_milestones and float_compare(
                    total_amount, 0.0, precision_rounding=currency.rounding) <= 0:
                continue
            if float_compare(total_amount, balance,
                             precision_rounding=currency.rounding) > 0:
                raise ValidationError(_(
                    "Insufficient budget balance for the payment "
                    "milestones in this budget period.\n\n"
                    "Budget Line: %(budget)s\n"
                    "Budget Period: %(date_from)s - %(date_to)s\n"
                    "Budget Balance: %(balance).2f\n"
                    "Total Milestone Amount: %(amount).2f"
                ) % {
                    "budget": budget_line.display_name,
                    "date_from": budget_line.date_from,
                    "date_to": budget_line.date_to,
                    "balance": balance,
                    "amount": total_amount,
                })

    @api.depends('purchase_id')
    def _compute_available_product_ids(self):
        for rec in self:
            rec.available_product_ids = rec.purchase_id.order_line.mapped('product_id')
   

    @api.constrains('recoupment_rate', 'purchase_id')
    def _check_recoupment_rate(self):
        
        for rec in self:

            # Individual rate cannot exceed 100
            if rec.recoupment_rate > 1:
                raise ValidationError(_(
                    "Recoupment Rate cannot exceed 100%."
                ))

            # Cannot be negative
            if rec.recoupment_rate < 0:
                raise ValidationError(_(
                    "Recoupment Rate cannot be negative."
                ))

            # Should not be less than PO advance percentage
            advance_percentage = (
                rec.purchase_id.advance_percentage or 0.0
            )

            if (
                rec.recoupment_rate
                and rec.recoupment_rate < advance_percentage
            ):
                raise ValidationError(_(
                    "Recoupment Rate cannot be less than "
                    "PO Advance Percentage."
                ) )

            # Total of all milestone recoupment rates
            total_rate = sum(
                rec.purchase_id.payment_milestone_ids.mapped(
                    'recoupment_rate'
                )
            )

            if total_rate > 1:
                raise ValidationError(_(
                    "Total Recoupment Rate of all milestones "
                    "cannot exceed 100%."
                ))
            
    # @api.onchange('percentage', 'purchase_id', 'product_ids')
    # def _onchange_percentage(self):
    #     for rec in self:
    #         rec.amount = 0.0
    
    #         if not rec.purchase_id or not rec.product_ids or not rec.percentage:
    #             continue
    
    #         _logger.info("Selected Product IDs: %s", rec.product_ids.ids)
    
    #         product_total = 0.0
    
    #         for line in rec.purchase_id.order_line:
    #             _logger.info(
    #                 "PO Product=%s ID=%s Subtotal=%s Match=%s",
    #                 line.product_id.display_name,
    #                 line.product_id.id,
    #                 line.price_subtotal,
    #                 line.product_id.id in rec.product_ids.ids
    #             )
    
    #             if line.product_id.id in rec.product_ids.ids:
    #                 product_total += line.price_subtotal
    
    #         _logger.info("Product Total = %s", product_total)
    
    #         rec.amount = product_total * (rec.percentage)
    def _is_amount_locked(self):
        """Milestones that are already completed or billed must keep their amount."""
        self.ensure_one()
        return False        # e.g. return bool(self.is_completed)

    def _get_base_amount(self):
        self.ensure_one()
        if self.purchase_line_id:
            return self.purchase_line_id.price_subtotal
        # no line selected: old behaviour, all order lines of the selected products
        if not self.purchase_id or not self.product_ids:
            return 0.0
        lines = self.purchase_id.order_line.filtered(
            lambda l: not l.display_type and l.product_id in self.product_ids
        )
        return sum(lines.mapped('price_subtotal'))

    @api.depends(
        'percentage',
        'product_ids',
        'purchase_line_id.price_subtotal',
        'purchase_id.order_line.price_subtotal',
        'purchase_id.order_line.product_id',
    )
    def _compute_percentage_amount(self):
        for rec in self:
            if rec._is_amount_locked():
                rec.amount = rec.amount             # keep the stored value
                continue
            rec.amount = rec._get_base_amount() * (rec.percentage or 0.0)

    @api.constrains('percentage', 'purchase_id', 'product_ids')
    def _check_total_percentage(self):
    
        for rec in self:
    
            if not rec.purchase_id:
                continue
    
            product_percentage = defaultdict(float)
    
            for line in rec.purchase_id.payment_milestone_ids:
    
                if not line.product_ids:
                    continue
    
                for product in line.product_ids:
                    product_percentage[product.id] += line.percentage
    
            # Validate each product separately
            for product_id, total in product_percentage.items():
    
                if total > 1:
    
                    product = self.env['product.product'].browse(product_id)
    
                    raise ValidationError(_(
                        "Total milestone percentage for product '%s' "
                        "cannot exceed 100%%."
                        
                    ) % (product.display_name))
    """@api.depends('amount', 'percentage')
    def _compute_amounts(self):
        for rec in self:
            rec.retention_amount = (
                rec.amount * rec.percentage 
            )

            rec.payable_amount = (
                rec.amount - rec.retention_amount
            )"""
            
    def action_open_vendor_bill(self):
        self.ensure_one()
    
        bill = self.purchase_id.invoice_ids.filtered(
            lambda m: m.move_type == 'in_invoice'
        )[:1]
    
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vendor Bill',
            'res_model': 'account.move',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_move_type': 'in_invoice',
                'default_partner_id': self.purchase_id.partner_id.id,
                'default_invoice_origin': self.purchase_id.name,
            }
        }
        
    @api.depends('amount', 'retention_rate')
    def _compute_retention_amount(self):
        for rec in self:
            rec.retention_amount = (
                rec.amount * rec.retention_rate
            )
   
    @api.constrains('schedule_date', 'purchase_id')
    def _check_unique_schedule_date(self):
        for rec in self:
            if not rec.schedule_date or not rec.purchase_id:
                continue

            # 1. Check for duplicate schedule date
            duplicate = self.search([
                ('purchase_id', '=', rec.purchase_id.id),
                ('schedule_date', '=', rec.schedule_date),
                ('id', '!=', rec.id),
            ], limit=1)

            if duplicate:
                raise ValidationError(_(
                    "Schedule Date '%s' is already used in another milestone.\n"
                    "Each milestone must have a unique Schedule Date."
                ) % rec.schedule_date)

            # 2. Check schedule date is within PO period
            po = rec.purchase_id
            if po.start_date and po.end_date:
                if rec.schedule_date < po.start_date or rec.schedule_date > po.end_date:
                    raise ValidationError(_(
                        "The Schedule Date (%(schedule)s) must be between the Purchase "
                        "Order Start Date (%(start)s) and End Date (%(end)s)."
                    ) % {
                        'schedule': rec.schedule_date,
                        'start': po.start_date,
                        'end': po.end_date,
                    })


            