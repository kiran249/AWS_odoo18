import json
import calendar
from datetime import date
from lxml import etree
from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError
from datetime import date, timedelta
from markupsafe import Markup
import logging
_logger = logging.getLogger(__name__)

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    BLOCKING_STATES = ('draft', 'pending_approval', 'approved', 'in_process', 'paid')

    sequence = fields.Integer(default=10)
    
    treasury_type = fields.Selection([
        ('central_treasury', 'State Treasury'),
        ('provincial_treasury', 'Provincial Treasury'),
        ('district_treasury', 'District Treasury'),
        ('self_processing', 'Self Processing')
    ], string='Treasury Type')

    bill_id = fields.Many2one(
    'account.move',
    string='Bill',
    domain="[('treasury_type', '=', treasury_type),"
           " ('move_type', '=', 'in_invoice'),"
           " ('sub_status_id.status_type', '=', 'active'),"
           " ('state', '=', 'posted')]",)

    state = fields.Selection(
        selection_add=[
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        ondelete={
            'pending_approval': 'set default',
            'approved': 'set default',
            'rejected': 'set default',
        },
    )

    bill_date = fields.Date(
        related='bill_id.invoice_date',
        string='Bill Date',
        store=True,
    )
    bill_type = fields.Selection(
        related='bill_id.bill_type',
        string='Bill Type',
        store=True,
    )
    priority = fields.Integer(
        related = 'bill_id.sequence',
        string='Priority',
        store=True,
        index=True
    )

    payment_release_type = fields.Selection(
    selection=[
        ('individual', 'Single Payment'),
        ('batch', 'Batched Payment'),
    ],
    string='Payment Release',
    readonly=True,
    required=False
    )

    payment_mode = fields.Many2one(
    "account.payment.mode",
    string="Payment Mode")

    sub_status_id = fields.Many2one("sub.status", string="Sub Status", readonly=True)

    # journal_id = fields.Many2one(
    #     'account.journal',
    #     string='Journal',
    #     required=False,
    # )

    payment_state = fields.Selection([
    ('rejected', 'Rejected'),
    ('issued', 'Cheque Issued'),
    ('on_hold', 'On Hold'),
    ('paid', 'Paid'),
    ('waiting', 'Awaiting Bank Confirmation'),
    ('to_be_submitted', 'To be Submitted')],
    string="Bank Payment Status", default="to_be_submitted", tracking=True, readonly=True, store=True)

    is_returned_for_correction = fields.Boolean(
    string="Returned for Correction",
    default=False,
    copy=False)
    
    voucher_number = fields.Char(
    string="Voucher Number",
    copy=False,
    readonly=True,
    index=True,translate=True)

    correction_tag_ids = fields.Many2many(
    'bill.correction.tag',
    string="Correction Tags")

    is_payment_request = fields.Boolean(
    string="Is Payment Request",
    default=False,
    copy=False,)

    payment_order_line_ids = fields.One2many(
    'payment.order.line', 'payment_request_id', string="Order Lines")

    active_order_id = fields.Many2one(
        'payment.order', string="Active Payment Order",
        compute='_compute_order_links', store=True,help="the payment order in which the payment request is currently active."
    )
    paid_order_id = fields.Many2one(
        'payment.order', string="Paid Payment Order",
        compute='_compute_order_links', store=True,help="This fields stores the payment order in which the payment request got paid."
    )
    all_order_ids = fields.Many2many(
        'payment.order', string="All Payment Orders",
        compute='_compute_order_links', store=True,help="This field store the payment orders in which the request is part of."
    )

    @api.depends(
        'payment_order_line_ids',
        'payment_order_line_ids.payment_state_frozen',
        'payment_order_line_ids.payment_state',
        'payment_order_line_ids.payment_order_id',
    )
    def _compute_order_links(self):
        for payment in self:
            lines = payment.payment_order_line_ids
            payment.all_order_ids = lines.payment_order_id
            payment.active_order_id = lines.filtered(
                lambda l: not l.payment_state_frozen)[:1].payment_order_id
            payment.paid_order_id = lines.filtered(
                lambda l: l.payment_state == 'paid')[:1].payment_order_id

    # def init(self):
    #     tools.create_index(
    #         self._cr,
    #         'account_payment_unique_live_bill_pr',
    #         self._table,
    #         ['bill_id'],
    #         where="bill_id IS NOT NULL AND state IN "
    #             "('draft','pending_approval','approved','in_process','paid')",
    #     )

    # @api.constrains('bill_id')
    # def _check_unique_bill_payment_request(self):
    #     for payment in self:
    #         # scope to payment requests only
    #         if not payment.bill_id:
    #             continue

    #         existing = self.search([
    #             ('bill_id', '=', payment.bill_id.id),
    #             ('id', '!=', payment.id),
    #             ('state', 'in', self.BLOCKING_STATES),
    #         ], limit=1)

    #         if not existing:
    #             continue

    #         ref = existing.voucher_number or existing.name

    #         if existing.state == 'draft':
    #             raise ValidationError(_(
    #                 "A draft payment request (%s) already exists for bill %s.\n"
    #                 "Please cancel it before creating a new one.",
    #                 ref, payment.bill_id.name,
    #             ))
    #         raise ValidationError(_(
    #             "A payment request (%s) is already in progress for bill %s. "
    #             "You can't create another one for the same bill.",
    #             ref, payment.bill_id.name,
    #         ))

    @api.constrains('bill_id', 'state')
    def _check_unique_bill_payment_request(self):
        for payment in self:
            if not payment.bill_id or payment.state not in self.BLOCKING_STATES:
                continue
            dup = self.search([
                ('bill_id', '=', payment.bill_id.id),
                ('id', '!=', payment.id),
                ('state', 'in', self.BLOCKING_STATES),
            ], limit=1)
            if dup:
                raise ValidationError(_(
                    "Bill %(bill)s already has a live payment request (%(ref)s).",
                    bill=payment.bill_id.name, ref=dup.voucher_number or dup.name))


    @api.onchange('payment_mode')
    def _onchange_payment_mode(self):
        self.ensure_one()

        if not self.journal_id:
            self.payment_method_line_id = False
            return

        if self.payment_mode.payment_category == 'cheque':
            payment_method_line = self.env['account.payment.method.line'].search([
                ('journal_id', '=', self.journal_id.id),
                ('is_cheque', '=', True),
            ], limit=1)

            self.payment_method_line_id = payment_method_line or False
        else:
            available = self.journal_id._get_available_payment_method_lines('outbound')
            self.payment_method_line_id = available[:1]._origin or False


    @api.constrains('payment_method_line_id', 'treasury_type', 'journal_id')
    def _check_payment_method_line_id(self):
        for pay in self:
            # Payment method is required only for self_processing
            if pay.treasury_type == 'self_processing' and not pay.payment_method_line_id:
                raise ValidationError(
                    _("Please define a payment method line on your payment.")
                )

            # If a payment method is selected, make sure it belongs to the journal
            if (
                pay.payment_method_line_id
                and pay.payment_method_line_id.journal_id
                and pay.payment_method_line_id.journal_id != pay.journal_id
            ):
                raise ValidationError(
                    _(
                        "The selected payment method is not available for this payment, "
                        "please select the payment method again."
                    )
                )
            
    
    @api.onchange('treasury_type')
    def _onchange_treasury_type(self):
        if not self.treasury_type:
            self.journal_id = False
            return

        journal = self.env['account.journal'].search([
            ('treasury_type', '=', self.treasury_type),
        ], limit=1)


        self.journal_id = journal

    # @api.depends('available_journal_ids')
    # def _compute_journal_id(self):
    #     if self.env.context.get('is_payment_request'):
    #         for payment in self:
    #             payment.journal_id = payment.journal_id  # explicit no-op so the compute assigns every record
    #         return
    #     return super()._compute_journal_id()

    payment_reversal_ids = fields.One2many(
        "account.move",
        "reversal_payment_request_id",
        string="Payment Reversals",
        copy=False,
        help="Payment reversals raised against this payment request.",
    )

    payment_reversal_count = fields.Integer(
        string="Payment Reversal Count",
        compute="_compute_payment_reversal_count",
    )

    @api.depends("payment_reversal_ids")
    def _compute_payment_reversal_count(self):
        for payment in self:
            payment.payment_reversal_count = len(payment.payment_reversal_ids)

    def action_view_payment_reversals(self):
        """Smart button: the reversal(s) raised against this request."""
        self.ensure_one()

        form_view_id = self.env.ref(
            "tbip_payment_processing.view_move_form_tbip_payment_reversal"
        ).id

        action = {
            "name": _("Payment Reversals"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "target": "current",
            "domain": [("id", "in", self.payment_reversal_ids.ids)],
            # Read-only: the smart button only shows the reversals already
            "context": {
                "default_move_type": "in_refund",
                "default_is_payment_reversal": True,
                "create": False,
                "edit": False,
                "delete": False,
            },
        }

        if len(self.payment_reversal_ids) == 1:
            action["views"] = [(form_view_id, "form")]
            action["res_id"] = self.payment_reversal_ids.id
        else:
            action["views"] = [
                (self.env.ref("account.view_invoice_tree").id, "list"),
                (form_view_id, "form"),
            ]

        return action

    @api.onchange('treasury_type')
    def _onchange_treasury_type_1(self):
        """Drop the bill when it no longer matches the treasury type."""
        if self.bill_id and self.bill_id.treasury_type != self.treasury_type:
            self.bill_id = False

    @api.onchange('bill_id')
    def _onchange_bill_id(self):
        if self.bill_id:
            bill = self.bill_id
            if bill.partner_id:
                self.partner_id = bill.partner_id
            if bill.partner_bank_id:
                self.partner_bank_id = bill.partner_bank_id
            if bill.segment1:
                self.segment1 = bill.segment1
            if bill.segment2:
                self.segment2 = bill.segment2
            if bill.segment3:
                self.segment3 = bill.segment3
            if bill.segment4:
                self.segment4 = bill.segment4
            if bill.segment5:
                self.segment5 = bill.segment5
            if bill.segment6:
                self.segment6 = bill.segment6
            if bill.amount_residual:
                self.amount = bill.amount_residual
            if bill:
                self.memo = bill.name

                # restrict payment_mode based on bill type
            if bill.bill_type_id.bill_type in ('payroll_bill', 'contract_bill'):
                # exclude cash modes for payroll/contract bills
                if self.payment_mode.payment_category == 'cash':
                    self.payment_mode = False   # clear an already-chosen cash mode
                return {
                    'domain': {
                        'payment_mode': [('payment_category', '!=', 'cash')],
                    }
                }
            else:
                return {'domain': {'payment_mode': []}}   # no restriction
        else:
            # bill cleared -> clear the derived fields too
            self.partner_id = False
            self.partner_bank_id = False
            self.segment1 = False
            self.segment3 = False
            self.segment4 = False
            self.segment5 = False
            self.segment6 = False
            self.amount = False
            self.memo = False
            return {'domain': {'payment_mode': []}}   # reset the domain too
        

    @api.constrains('payment_mode', 'bill_id')
    def _check_payment_mode_for_bill_type(self):
        for rec in self:
            if (rec.bill_id.bill_type_id.bill_type in ('payroll_bill', 'contract_bill')
                    and rec.payment_mode.payment_category == 'cash'):
                raise ValidationError(_(
                    "Cash payment mode is not allowed for payroll or contract bills."
                ))

    # @api.onchange('payment_type', 'partner_id', 'destination_account_id', 'bill_id',
    #               'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    #               'segment6', 'segment7', 'segment8', 'segment9', 'segment10')
    # def onchange_partner_id(self):
    #     # running the original logic from allocation module first
    #     res = super().onchange_partner_id()

    #     # now the lines are built — tick full_rec on the one(s) from the selected bill
    #     if self.bill_id:
    #         for line in self.due_line_ids:
    #             if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
    #                 line.full_rec = True
    #         for line in self.due_cr_line_ids:
    #             if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
    #                 line.full_rec = True

    #     return res
    
    # @api.onchange('payment_type', 'partner_id', 'destination_account_id', 'bill_id', 'amount',
    #           'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    #           'segment6', 'segment7', 'segment8', 'segment9', 'segment10')
    # def onchange_partner_id(self):
    #     res = super().onchange_partner_id()

    #     if self.bill_id:
    #         for line in self.due_line_ids:
    #             if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
    #                 # tick only when payment amount matches the line's balance
    #                 line.full_rec = self.currency_id.is_zero(self.amount - line.balance_amount)
    #                 # push the payment amount into all_amount
    #                 line.all_amount = self.amount
    #         for line in self.due_cr_line_ids:
    #             if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
    #                 line.full_rec = self.currency_id.is_zero(self.amount - line.balance_amount)
    #                 line.all_amount = self.amount

    #     return res

    @api.onchange('payment_type', 'partner_id', 'destination_account_id', 'bill_id', 'amount',
              'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
              'segment6', 'segment7', 'segment8', 'segment9', 'segment10')
    def onchange_partner_id(self):
        res = super().onchange_partner_id()

        if self.bill_id:
            # keep only the line(s) belonging to the selected bill
            kept = self.due_line_ids.filtered(
                lambda l: l.move_line_id and l.move_line_id.move_id.id == self.bill_id.id
            )
            self.due_line_ids = kept

            kept_cr = self.due_cr_line_ids.filtered(
                lambda l: l.move_line_id and l.move_line_id.move_id.id == self.bill_id.id
            )
            self.due_cr_line_ids = kept_cr

            # now set full_rec / all_amount on the surviving line(s)
            for line in self.due_line_ids:
                line.full_rec = self.currency_id.is_zero(self.amount - line.balance_amount)
                line.all_amount = self.amount
            for line in self.due_cr_line_ids:
                line.full_rec = self.currency_id.is_zero(self.amount - line.balance_amount)
                line.all_amount = self.amount

        return res

    # def _check_cash_limit_release_plan_for_payments(self):
    #     """Validate Cash Limit Release Plan after approving a payment."""
    #     for rec in self:
    #         if rec.payment_type != 'outbound' or not rec.segment1:
    #             continue

    #         payment_date = rec.date

    #         release_plan = self.env['cash.limit.release.plan'].search([
    #             ('segment1', '=', rec.segment1.id),
    #             ('state', '=', 'approved'),
    #             ('date_from', '<=', payment_date),
    #             ('date_to', '>=', payment_date),
    #         ], limit=1)

    #         if not release_plan:
    #             raise UserError(_(
    #                 "No approved Cash Limit Release Plan "
    #                 "found for organisation '%s' on %s."
    #             ) % (rec.segment1.name, payment_date))

    #         if rec.amount > release_plan.weekly_balance:
    #             raise UserError(_(
    #                 "The payment amount (%s) exceeds the "
    #                 "available Cash Limit Balance (%s) for the period %s to %s."
    #             ) % (rec.amount, release_plan.weekly_balance, release_plan.date_from, release_plan.date_to))


    @api.depends('journal_id')
    def _compute_currency_id(self):
        super()._compute_currency_id()

        for pay in self:
            if not pay.journal_id:
                pay.currency_id = pay.company_id.currency_id

            
    # @api.constrains("amount")
    # def _check_amount_against_balance_due_amount(self):
    #     for payment in self:
    #         if payment.payment_type == "outbound":
    #             total_balance = sum(
    #                 payment.due_line_ids.mapped("balance_amount")
    #             )

    #             if payment.amount > total_balance:
    #                 raise ValidationError(
    #                     "The payment amount cannot be higher than the "
    #                     "available balance amount."
    #                 )
            
    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('is_payment_request'):
            sequence = self.env['ir.sequence']
            active_sub_status = self.env['sub.status'].search([
                ('status_type', '=', 'new'),
                ('model_ids.model', '=', self._name),
            ], limit=1)
            for vals in vals_list:
                vals['voucher_number'] = sequence.next_by_code('account.payment.request')
                if active_sub_status:
                    vals['sub_status_id'] = active_sub_status.id
        return super().create(vals_list)
    
    #------------------------------------Payment Cancel Methods----------------------------

    debit_note_justification = fields.Text(
        string="Debit Note Payment Justification",
        readonly=True,
        copy=False,
        tracking=True,
        help="Why the Debit Note was paid directly instead of being recovered "
        "from the vendor's next bill.",
    )

    cancellation_reason = fields.Text(
    string="Reason for Cancellation",
    readonly=True,
    tracking=True)

    def action_payment_cancel(self):
        for rec in self:
            rec.action_cancel()
        return True
    
    # def action_cancel_and_notify(self):
    #     self.ensure_one()
    #     if not self.cancellation_reason:
    #         raise UserError(_("Please enter a reason before cancelling and notifying."))
    #     bill = self.bill_id
    #     if not bill:
    #         raise UserError(_("No bill is linked to this payment."))

    #     # self.action_cancel()                <-- real cancellation but it should be done from Spending Unit, not here...
    #     # self.payment_state = 'canceled'

    #     creator = bill.create_uid
    #     body = _("Payment %s was cancelled.\nReason: %s") % (
    #         self.name or '', self.cancellation_reason)
    #     bill.message_post(
    #         body=body, subject=_("Payment Cancelled"),
    #         partner_ids=creator.partner_id.ids,
    #         message_type='comment', subtype_xmlid='mail.mt_comment',
    #     )
    #     bill.activity_schedule(
    #         act_type_xmlid='mail.mail_activity_data_todo',
    #         summary=_("Follow up on cancelled payment"),
    #         note=body, user_id=creator.id,
    #     )
    #     return True
    
    def action_cancel_and_notify(self):
        self.ensure_one()
        if not self.cancellation_reason:
            raise UserError(_("Please enter a reason before cancelling and notifying the spending unit."))
        bill = self.bill_id
        if not bill:
            raise UserError(_("No bill is linked to this payment."))

        self.action_cancel()
        # self.payment_state = 'canceled'

        # recipients: bill creator + reviewers (done_by on each reviewer line)
        reviewer_users = bill.review_ids.mapped('done_by')   # users who completed each tier review
        recipient_users = (bill.create_uid | reviewer_users) \
            .filtered(lambda u: u.active and u.partner_id)
        recipient_partners = recipient_users.mapped('partner_id')

        # @mention anchors — makes the users clickable/visible in the chatter body
        mentions = Markup(' ').join(
        Markup('<a href="#" class="o_mail_redirect" data-oe-model="res.partner" '
               'data-oe-id="%s">@%s</a>') % (p.id, p.name)
        for p in recipient_partners)

        body = Markup("%s<br/>Payment %s was cancelled.<br/>Reason: %s") % (
        mentions,
        self.name or '',
        self.cancellation_reason,)

        bill.message_post(
        body=body,
        subject=_("Payment Cancelled"),
        partner_ids=recipient_partners.ids,
        message_type='comment',
        subtype_xmlid='mail.mt_comment',)

        # to-do for the creator (unchanged from before)
        bill.activity_schedule(
            act_type_xmlid='mail.mail_activity_data_todo',
            summary=_("Follow up on cancelled payment"),
            note=self.cancellation_reason,
            user_id=bill.create_uid.id,
        )

        tag = self.env.ref('tbip_payment_processing.bill_correction_tag_returned',raise_if_not_found=False)
        if tag:
            self.correction_tag_ids = [(4, tag.id)]      # the payment
            if bill:
                bill.correction_tag_ids = [(4, tag.id)]  # the bill

        self.is_returned_for_correction = True

        # after tagging the bill as returned for correction:
        returned_status = self.env['sub.status'].search([
            ('status_type', '=', 'rejected'),          # <-- bill's "returned/correction" status_type
            ('model_ids.model', '=', 'account.move'),
        ], limit=1)
        if returned_status and bill:
            bill.sudo().sub_status_id = returned_status

        return True

    def write(self, vals):
        res = super().write(vals)
        if vals.get('payment_state') == 'paid':
            to_post = self.filtered(
                lambda p: p.state == 'approved' and p.payment_type == 'outbound')
            for payment in to_post:
                payment.with_company(payment.company_id)._build_bill_allocation()  # scope to own bill
            to_post.sudo().action_post()
        return res
    
    def action_open_cancel_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Cancel Payment"),
            'res_model': 'payment.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_id': self.id,
                'default_reason': self.cancellation_reason or False,
            },
        }
    
    # ----------------ppost method visibility----------------------------

    is_cash_journal = fields.Boolean(
        string='Is Cash Journal', compute='_compute_is_cash_journal',
        help='True when the selected journal is of type Cash. Gates all '
             'denomination buttons and validations.')
    
    active_order_state = fields.Selection(
    related='active_order_id.state',
    string="Active Order Status",
    store=True)
    
    @api.depends('journal_id', 'journal_id.type')
    def _compute_is_cash_journal(self):
        for payment in self:
            payment.is_cash_journal = payment.journal_id.type == 'cash'

    def _build_bill_allocation(self):
        """Populate the due-line allocation against this request's bill, so that
        posting reconciles the payment and clears the bill. Mirrors what
        onchange_partner_id does in the form — which does NOT fire on the
        background create used when fetching bills into a payment order."""
        self.ensure_one()
        bill = self.bill_id
        if not bill or not self.partner_id or not self.destination_account_id:
            return

        # the partner's open move lines on the destination (payable) account,
        # scoped by segment — the exact set the form's onchange builds from
        lines = self.get_allocation_lines_domain(self.destination_account_id.id, self.partner_id)
        bill_lines = lines.filtered(lambda l: l.move_id.id == bill.id)
        if not bill_lines:
            return

        due_vals = [(5, 0, 0)]   # clear any existing, then build fresh
        for ml in bill_lines:
            due_vals.append((0, 0, {
                'move_line_id': ml.id,
                'company_id': ml.company_id.id,
                'account_id': ml.account_id.id,
                'label': ml.name,
                'date': ml.date,
                'due_date': ml.date_maturity,
                'org_amount': abs(ml.debit - ml.credit),
                'balance_amount': abs(ml.amount_residual),
                'all_amount': self.amount,
                'full_rec': self.currency_id.is_zero(self.amount - abs(ml.amount_residual)),
            }))
        self.due_line_ids = due_vals