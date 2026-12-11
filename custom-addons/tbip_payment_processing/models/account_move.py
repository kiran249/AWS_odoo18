from odoo import _, models, fields, api
from odoo.exceptions import AccessError, ValidationError, UserError
from collections import defaultdict
from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo.tools.misc import format_amount

REVERSAL_INITIATOR_GROUP = "tbip_payment_processing.group_payment_reversal_initiator"
REVERSAL_CONFIRM_GROUP = "tbip_payment_processing.group_payment_reversal_confirm"
REVERSAL_SEQUENCE_CODE = "account.payment.reversal"

# Extra payment statuses for the reversal flow.
REVERSAL_PAYMENT_STATES = [
    ("paid_reversed", "Reversed"),
    ("partial_reversed", "Partial Reversed"),
    ("reversed_recovered", "Paid & Recover"),
    ("partial_recovered", "Partial & Recover"),
]
# 'set default' is not usable: `payment_state` has no default.
REVERSAL_PAYMENT_STATE_ONDELETE = {
    key: "set null" for key, _label in REVERSAL_PAYMENT_STATES
}


class AccountMove(models.Model):
    _inherit = 'account.move'
    
    sequence = fields.Integer(default=10)

    bill_type_priority = fields.Integer(
        related='bill_type_id.priority',
        string='Bill Type Priority',
        store=True,
    )
    active = fields.Boolean(default=True)

    is_payment_reversal = fields.Boolean(
        string="Is Payment Reversal",
        copy=False,
        tracking=True,
        help="Marks this credit note as a payment reversal rather than a "
        "regular commercial credit note.",
    )
    # Only "Released Payments" is exposed in the UI; "Un Released Payments"
    # is kept for the pre-GL sub-process and stays hidden.
    reversal_stage = fields.Selection(
        selection=[
            ("post_gl", "Released Payments"),
            ("pre_gl", "Un Released Payments"),
        ],
        string="Reversal Type",
        default="post_gl",
        copy=False,
        tracking=True,
        help="Released Payments: the payment reached the General Ledger, so a "
        "supplier debit note reverses the expense.\n"
        "Un Released Payments: the payment never reached the GL, so only the "
        "budget and cash plan encumbrance are released.",
    )

    # ------------------------------------------------------------------
    # Entry point: pick the Payment Order, then the Payment Request in it.
    # ------------------------------------------------------------------
    reversal_order_id = fields.Many2one(
        comodel_name="payment.order",
        string="Payment Order",
        domain="['&', ('state', '=', 'approved'), "
        "'|', ('sub_status_id', '=', False), "
        "('sub_status_id.status_type', '=', 'ready_to_process')] "
        "+ [('payment_request_line_ids.payment_state', '=', 'paid')]",
        copy=False,
        tracking=True,
        help="Approved Payment Order holding the payment to reverse.",
    )
    reversal_payment_request_id = fields.Many2one(
        comodel_name="account.payment",
        string="Payment Request",
        domain="[('id', 'in', [])] "
            "if not partner_id or not reversal_stage else "
            "[('payment_type', '=', 'outbound'), "
            "('bill_id', '!=', False), "
            "('partner_id', '=', partner_id)] "
            "+ ([('id', 'in', reversal_available_payment_request_ids)] "
            "if reversal_stage == 'post_gl' "
            "else [('sub_status_id.status_type', '=', 'rejected'), "
            "('state', 'not in', ('paid', 'canceled'))])",
        copy=False,
        tracking=True,
        index='btree_not_null',
        help="The Payment Request being reversed. The bill, payment date, "
        "reference and amounts are all fetched from it.",
    )
    # Scopes the domain above. Odoo 18 ignores a domain returned from an
    # onchange, so the allowed ids have to live in a real field.
    reversal_available_payment_request_ids = fields.Many2many(
        comodel_name="account.payment",
        compute="_compute_reversal_available_payment_request_ids",
        string="Available Payment Requests",
        help="Technical field: paid Payment Requests in the selected "
        "Payment Order.",
    )
    # Paid bills in the selected Payment Order.
    reversal_available_bill_ids = fields.Many2many(
        comodel_name="account.move",
        compute="_compute_reversal_available_bill_ids",
        string="Available Bills",
        help="Technical field: paid bills in the selected Payment Order.",
    )
    # The Payment Request is auto-generated and unknown to the user, so the
    # payment date comes from the Payment Order instead.
    reversal_payment_date = fields.Date(
        related="reversal_order_id.date",
        string="Payment Date",
        readonly=True,
        help="Date of the Payment Order the bill was paid in.",
    )
    reversal_payment_reference = fields.Char(
        string="Payment Reference",
        compute="_compute_reversal_payment_details",
        help="Reference of the original payment.",
    )
    reversal_spending_unit_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="Spending Unit",
        compute="_compute_reversal_payment_details",
        help="Spending Unit / Line Ministry of the original bill.",
    )
    reversal_bill_serial = fields.Char(
        string="Bill Serial Number",
        compute="_compute_reversal_payment_details",
        help="Serial number of the reversed bill.",
    )
    reversal_expenditure_period = fields.Char(
        string="Expenditure Period",
        compute="_compute_reversal_payment_details",
        help="Accounting period of the original bill.",
    )
    reversal_gross_amount = fields.Monetary(
        string="Gross Amount",
        compute="_compute_reversal_payment_details",
        currency_field="currency_id",
        help="Untaxed total of the original bill.",
    )
    reversal_tax_amount = fields.Monetary(
        string="Tax Deducted",
        compute="_compute_reversal_payment_details",
        currency_field="currency_id",
        help="Tax deducted on the original bill.",
    )
    reversal_net_amount = fields.Monetary(
        string="Net Pay",
        compute="_compute_reversal_payment_details",
        currency_field="currency_id",
        help="Net payable of the original bill.",
    )

    reversal_payment_amount = fields.Monetary(
        related="reversal_payment_request_id.amount",
        string="Payment Amount",
        currency_field="currency_id",
        readonly=True,
        help="Amount of the selected payment request; the reversal must "
        "match the initial payment.",
    )

    # Picked by the user from the paid bills of the Payment Order. Still
    # filled from the Payment Request when one is set (debug / pre_gl).
    reversal_bill_id = fields.Many2one(
        comodel_name="account.move",
        string="Bill to Reverse",
        compute="_compute_reversal_bill_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', [])] "
            "if not partner_id else "
            "[('id', 'in', reversal_available_bill_ids), "
            "('payment_state', '!=', 'paid_reversed'), "
            "('partner_id', '=', partner_id)]",
        copy=False,
        tracking=True,
        index='btree_not_null',
        help="Paid vendor bill of the selected Payment Order to reverse.",
    )
    payment_reversal_ids = fields.One2many(
        comodel_name="account.move",
        inverse_name="reversal_bill_id",
        string="Payment Reversals",
        copy=False,
    )
    fully_reversed = fields.Boolean(
        string="Fully Reversed",
        compute="_compute_fully_reversed",
        help="True once posted reversals against this bill have reached its "
        "reversible cap.",
    )
    is_reversal_initiator_user = fields.Boolean(
        string="Reversal Initiator User",
        compute="_compute_is_reversal_initiator_user",
        store=False,
        copy=False,
    )

    reversal_count = fields.Integer(
        string="Payment Reversal Count",
        compute="_compute_reversal_count",
        help="Number of reversals raised against this bill. Hides the smart "
        "button when zero.",
    )

    warning_message = fields.Char(
        string="Reversal Warning",
        copy=False,
        help="Warning kept on the form when the bill already has a previous "
        "payment reversal.",
    )

    reversal_bill_amount_total = fields.Monetary(
        string="Bill Amount",
        related="reversal_bill_id.amount_total",
        currency_field="currency_id",
        readonly=True,
        help="Total amount of the original bill being reversed.",
    )
    previously_reversed_amount = fields.Monetary(
        string="Reversed Amount",
        compute="_compute_reversal_balance",
        currency_field="currency_id",
        help="Amount already reversed against this bill by other posted "
        "reversals.",
    )
    remaining_reversible_amount = fields.Monetary(
        string="Amount to Reverse",
        compute="_compute_reversal_balance",
        currency_field="currency_id",
        help="Balance left to reverse. This reversal cannot exceed it.",
    )
    reversal_amount = fields.Monetary(
        string="Reversal Amount",
        currency_field="currency_id",
        copy=False,
        help="Amount to reverse. Click 'Apply Amount' to spread it across the "
        "bill lines pro-rata.",
    )

    # `status_in_payment` mirrors `payment_state` but has its own selection
    # list, so both need the new values.
    # Display only: in_payment is shown as "Paid" and paid as
    # "Paid & Reconciled" (keys and logic unchanged). Also used by the chatter.
    payment_state = fields.Selection(
        selection_add=REVERSAL_PAYMENT_STATES + [
            ("in_payment", "Paid"),
            ("paid", "Paid & Reconciled"),
        ],
        ondelete=REVERSAL_PAYMENT_STATE_ONDELETE,
    )
    # Display only: same labels on the list/kanban status column.
    status_in_payment = fields.Selection(
        selection_add=REVERSAL_PAYMENT_STATES + [
            ("in_payment", "Paid"),
            ("paid", "Paid & Reconciled"),
        ],
    )

    # domain for bill_id filter in payment order line model

    has_active_payment_request = fields.Boolean(
        string="On an Active Payment Order",
        compute="_compute_has_active_payment_request",
        search="_search_has_active_payment_request",
    )

    # method for sub status modification when a bill's associated payment got rejected from treasuru operation division

    def set_rejected_sub_status(self):
        """Set the 'Rejected' sub status on these bills (account.move)."""
        move_model = self.env["ir.model"]._get("account.move")
        rejected = self.env["sub.status"].search([
            ("status_type", "=", "rejected"),
            ("model_ids", "in", move_model.id),
        ], limit=1)
        if rejected:
            self.sudo().write({"sub_status_id": rejected.id})
        return rejected

    def _active_pr_domain(self):
        """Payment requests that lock a bill to an order.
        Only an ON-HOLD request frees the bill for reuse; every other state
        (including cancelled or rejected) keeps it locked, because those happen
        for a specific reason and must be handled deliberately, not auto-recycled."""
        return [
            ('is_payment_request', '=', True),
            ('bill_id', '!=', False),
            ('payment_state', '!=', 'on_hold'),
            ('state', '!=', 'canceled'),   # a cancelled (trashed) request no longer locks its bill
        ]

    def _compute_has_active_payment_request(self):
        PR = self.env['account.payment'].sudo()
        for move in self:
            move.has_active_payment_request = bool(
                PR.search_count(self._active_pr_domain() + [('bill_id', '=', move.id)])
            )

    def _search_has_active_payment_request(self, operator, value):
        if operator not in ('=', '!='):
            raise UserError(_("Unsupported operator for has_active_payment_request."))
        blocked_ids = self.env['account.payment'].sudo().search(
            self._active_pr_domain()).mapped('bill_id').ids
        want_blocked = (operator == '=' and value) or (operator == '!=' and not value)
        return [('id', 'in' if want_blocked else 'not in', blocked_ids)]

    # ------------------------------------------------------------------
    # Debit Note (in_refund): reasons for cancel
    # ------------------------------------------------------------------

    cancellation_reason = fields.Text(
        string="Reason for Cancellation",
        readonly=True,
        copy=False,
        tracking=True,
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    correction_tag_ids = fields.Many2many('bill.correction.tag', string="Tags", copy=False)

    @api.depends("is_payment_reversal")
    def _compute_is_reversal_initiator_user(self):
        is_initiator = self.env.user.has_group(REVERSAL_INITIATOR_GROUP)

        for move in self:
            move.is_reversal_initiator_user = (
                move.is_payment_reversal and is_initiator
            )

    def _tbip_cash_settled_amount(self, bill):
        """Amount of `bill` actually settled in cash.
        """
        if not bill:
            return 0.0
        settled = 0.0
        AccountMoveLine = self.env["account.move.line"]
        for partial in bill._get_all_reconciled_invoice_partials():
            counterpart = AccountMoveLine.browse(partial["aml_id"]).move_id
            if counterpart.is_payment_reversal:
                continue
            settled += partial["amount"]
        return settled

    def _reversal_cap(self, bill):
        """Max reversible against `bill`: the cash settled (post_gl) or the
        full bill total (pre_gl).
        """
        self.ensure_one()
        if self.reversal_stage == "post_gl":
            return self._tbip_cash_settled_amount(bill)
        return bill.amount_total

    @api.model
    def _reversal_request_domain(self, stage):
        """Base domain for Payment Requests eligible for `stage`.

        The request's own state tells the two sub-processes apart, so no new
        status is introduced: post_gl is `paid`, pre_gl is `rejected`.
        """
        domain = [
            ("payment_type", "=", "outbound"),
            ("partner_type", "=", "supplier"),
            ("treasury_type", "!=", False),
            ("bill_id", "!=", False),
        ]
        if stage == "post_gl":
            domain += [("state", "=", "paid")]
        else:
            # `reject_tier` writes only the sub-status, so a rejected request
            # can sit in any state. Excluding 'paid' keeps this branch
            # exclusive with post_gl; excluding 'canceled' drops requests
            # already closed by a completed reversal.
            domain += [
                ("sub_status_id.status_type", "=", "rejected"),
                ("state", "not in", ("paid", "canceled")),
            ]
        return domain

    @api.depends(
        "reversal_payment_request_id.bill_id",
        "reversal_payment_request_id.payment_order_line_ids.bill_id",
    )
    def _compute_reversal_bill_id(self):
        """Keep the bill picked by the user. A Payment Request set in debug
        mode fills the bill only when it does not already cover it.
        """
        for move in self:
            request = move.reversal_payment_request_id
            bill = move.reversal_bill_id
            # A request can cover several bills through its order lines.
            request_bills = (
                request.bill_id | request.payment_order_line_ids.bill_id
            )
            if request.bill_id and bill not in request_bills:
                bill = request.bill_id
            move.reversal_bill_id = bill

    @api.depends(
        "reversal_order_id",
        "reversal_order_id.payment_request_line_ids.state",
        "reversal_order_id.payment_request_line_ids.payment_request_id",
        "reversal_order_id.payment_request_line_ids.payment_request_id."
        "payment_state",
    )
    def _compute_reversal_available_payment_request_ids(self):
        """Paid Payment Requests in `reversal_order_id`, used to scope the
        Payment Request domain.
        """
        for move in self:
            order = move.reversal_order_id
            if not order:
                move.reversal_available_payment_request_ids = [(5, 0, 0)]
                continue
            paid_lines = order.payment_request_line_ids.filtered(
                lambda line: line.state == "paid"
                or line.payment_request_id.payment_state == "paid"
            )
            move.reversal_available_payment_request_ids = [
                (6, 0, paid_lines.payment_request_id.ids)
            ]

    @api.depends(
        "reversal_order_id",
        "reversal_order_id.payment_request_line_ids.bill_id",
        "reversal_order_id.payment_request_line_ids.state",
        "reversal_order_id.payment_request_line_ids.payment_state",
        "reversal_order_id.payment_request_line_ids.payment_request_id.bill_id",
    )
    def _compute_reversal_available_bill_ids(self):
        """Paid bills in `reversal_order_id`: bank status 'paid' or the
        Payment Request in process or paid. The bill is read from the order
        line, else from the line's Payment Request.
        """
        for move in self:
            order = move.reversal_order_id
            if not order:
                move.reversal_available_bill_ids = [(5, 0, 0)]
                continue
            paid_lines = order.payment_request_line_ids.filtered(
                lambda line: line.payment_state == "paid"
                or line.state in ("in_process", "paid")
            )
            bills = self.env["account.move"]
            for line in paid_lines:
                bills |= line.bill_id or line.payment_request_id.bill_id
            move.reversal_available_bill_ids = [(6, 0, bills.ids)]

    @api.depends("reversal_payment_request_id", "reversal_bill_id")
    def _compute_reversal_payment_details(self):
        """Pull the original payment/bill details shown on the reversal."""
        for move in self:
            request = move.reversal_payment_request_id
            bill = move.reversal_bill_id or request.bill_id

            move.reversal_payment_reference = (
                request.payment_reference or request.name or ""
            )
            move.reversal_spending_unit_id = bill.segment1 or request.segment1
            move.reversal_bill_serial = bill.name or bill.ref or ""
            move.reversal_expenditure_period = (
                bill.invoice_date.strftime("%m/%Y") if bill.invoice_date else ""
            )
            move.reversal_gross_amount = bill.amount_untaxed
            move.reversal_tax_amount = bill.amount_tax
            move.reversal_net_amount = bill.amount_total

    @api.depends(
        "payment_state",
        "amount_total",
        "amount_residual",
        "payment_reversal_ids.amount_total",
        "payment_reversal_ids.state",
    )
    def _compute_fully_reversed(self):
        """True once posted reversals reach the bill's reversible cap."""
        for bill in self:
            reversed_amount = sum(
                bill.payment_reversal_ids.filtered(
                    lambda m: m.state == "posted"
                ).mapped("amount_total")
            )
            settled = bill._tbip_cash_settled_amount(bill)
            rounding = bill.currency_id.rounding or 0.01
            cap = (
                settled
                if not float_is_zero(settled, precision_rounding=rounding)
                else bill.amount_total
            )
            bill.fully_reversed = bool(cap) and float_compare(
                reversed_amount, cap, precision_rounding=rounding
            ) >= 0

    @api.depends("payment_reversal_ids")
    def _compute_reversal_count(self):
        for move in self:
            move.reversal_count = len(move.payment_reversal_ids)

    @api.depends(
        "date",
        "auto_post",
        "state",
        "need_validation",
        "validation_status",
        "is_payment_reversal",
    )
    def _compute_hide_post_button(self):
        """Only the confirm group may post a payment reversal."""
        super()._compute_hide_post_button()

        can_confirm = self.env.user.has_group(REVERSAL_CONFIRM_GROUP)

        if not can_confirm:
            for record in self.filtered("is_payment_reversal"):
                record.hide_post_button = True

    @api.depends(
        "reversal_bill_id",
        "reversal_bill_id.amount_total",
        "reversal_bill_id.amount_residual",
        "reversal_stage",
        "is_payment_reversal",
    )
    def _compute_reversal_balance(self):
        """Amount already reversed on the bill, and what is left to reverse."""
        for move in self:
            move.previously_reversed_amount = 0.0
            move.remaining_reversible_amount = 0.0
            if not move.is_payment_reversal or not move.reversal_bill_id:
                continue

            bill = move.reversal_bill_id
            previous_reversals = self.env["account.move"].search([
                ("is_payment_reversal", "=", True),
                ("reversal_bill_id", "=", bill.id),
                ("state", "=", "posted"),
                ("id", "!=", move._origin.id),
            ])
            move.previously_reversed_amount = sum(
                previous_reversals.mapped("amount_total")
            )
            # Only the amount actually paid can be reversed.
            move.remaining_reversible_amount = (
                move._reversal_cap(bill) - move.previously_reversed_amount
            )

    @api.depends(
        # Base triggers, repeated: an undecorated override drops them all.
        "amount_residual",
        "move_type",
        "state",
        "company_id",
        "matched_payment_ids.state",
        # Reversal triggers.
        "is_payment_reversal",
        "reversal_bill_id",
        "payment_reversal_ids.state",
        "payment_reversal_ids.amount_total",
    )
    def _compute_payment_state(self):
        """Add the reversal statuses on top of the standard ones.

        1. Vendor bills and vendor credit notes only.
        2. The reversal record itself keeps its standard status.
        3. The bill that was reversed, and the bill the reversal is
           adjusted into, get a reversal status instead of 'partial'.
        """
        super()._compute_payment_state()

        for move in self:
            if move.payment_state == "invoicing_legacy" or move.state != "posted":
                continue
            if move.move_type not in ("in_invoice", "in_refund"):
                continue
            if move.is_payment_reversal:
                continue
            state = (
                move._tbip_reversed_payment_state()
                or move._tbip_recovered_payment_state()
            )
            if state:
                move.payment_state = state


    def _tbip_reversed_payment_state(self):
        """Status of a bill that was reversed, else False.

        Only a bill settled in cash qualifies. A before-GL reversal was
        never paid, so it keeps the standard status.
        """
        self.ensure_one()

        reversals = self.payment_reversal_ids.filtered(
            lambda m: m.state == "posted"
        )
        if not reversals:
            return False

        rounding = self.currency_id.rounding or 0.01
        settled = self._tbip_cash_settled_amount(self)
        if float_is_zero(settled, precision_rounding=rounding):
            return False

        reversed_amount = sum(reversals.mapped("amount_total"))
        if float_compare(
            reversed_amount, settled, precision_rounding=rounding
        ) >= 0:
            return "paid_reversed"
        return "partial_reversed"

    def _tbip_recovered_amount(self):
        """Amount of this bill settled by reversals of *other* bills.

        A reversal of this same bill is skipped: that is the reversal
        closing its own bill, not a recovery.
        """
        self.ensure_one()

        AccountMoveLine = self.env["account.move.line"]
        recovered = 0.0
        for partial in self._get_all_reconciled_invoice_partials():
            counterpart = AccountMoveLine.browse(partial["aml_id"]).move_id
            if not counterpart.is_payment_reversal:
                continue
            if counterpart.reversal_bill_id == self:
                continue
            recovered += partial["amount"]
        return recovered

    def _tbip_recovered_payment_state(self):
        """Status of a bill a reversal was adjusted into, else False.

        'Reversed & Recover' is reserved for a bill settled by the reversal
        alone. A bill only partly covered by the reversal stays on
        'Partial & Recover' even once the balance has been paid in cash:
        the rest was an ordinary payment, not a recovery.
        """
        self.ensure_one()

        rounding = self.currency_id.rounding or 0.01
        recovered = self._tbip_recovered_amount()
        if float_is_zero(recovered, precision_rounding=rounding):
            return False
        if float_compare(
            recovered, self.amount_total, precision_rounding=rounding
        ) >= 0:
            return "reversed_recovered"
        return "partial_recovered"

    # ------------------------------------------------------------------
    # Onchanges
    # ------------------------------------------------------------------

    @api.onchange("reversal_stage")
    def _onchange_reversal_stage(self):
        """Changing the reversal type invalidates the current selection."""
        if self.reversal_payment_request_id or self.reversal_bill_id:
            self.reversal_payment_request_id = False
            self.reversal_bill_id = False
            self.invoice_line_ids = [(5, 0, 0)]
            self.warning_message = False
            self.reversal_amount = 0.0

    @api.onchange("reversal_order_id")
    def _onchange_reversal_order_id(self):
        """Changing the Payment Order clears the bill picked from the old
        one. The new list comes from the computed domain, not from here.
        """
        if self.reversal_payment_request_id or self.reversal_bill_id:
            self.reversal_payment_request_id = False
            self.reversal_bill_id = False
            self.invoice_line_ids = [(5, 0, 0)]
            self.warning_message = False
            self.reversal_amount = 0.0

    # Replaced by `_onchange_reversal_bill_id`: the user now picks the bill,
    # and a request set in debug mode still fills the bill through
    # `_compute_reversal_bill_id`, which triggers that onchange.
    # @api.onchange("reversal_payment_request_id")
    # def _onchange_reversal_payment_request_id(self):
    #     """Fetch the bill and all reversal details from the request."""
    #     if not self.reversal_payment_request_id:
    #         self.warning_message = False
    #         self.reversal_amount = 0.0
    #         self.invoice_line_ids = [(5, 0, 0)]
    #         return
    #
    #     bill = self.reversal_payment_request_id.bill_id
    #     if not bill:
    #         return {
    #             "warning": {
    #                 "title": _("No Bill on the Payment Request"),
    #                 "message": _(
    #                     "Payment request %s has no bill attached, so there "
    #                     "is nothing to reverse.",
    #                     self.reversal_payment_request_id.display_name,
    #                 ),
    #             }
    #         }
    #     return self._fetch_reversal_bill_details(bill)

    @api.onchange("reversal_bill_id")
    def _onchange_reversal_bill_id(self):
        """Fetch all reversal details from the selected bill, and link the
        bill's latest Payment Request in the background.
        """
        if not self.reversal_bill_id:
            self.reversal_payment_request_id = False
            self.warning_message = False
            self.reversal_amount = 0.0
            self.invoice_line_ids = [(5, 0, 0)]
            return
        self.reversal_payment_request_id = (
            self._reversal_latest_payment_request(self.reversal_bill_id)
        )
        return self._fetch_reversal_bill_details(self.reversal_bill_id)

    def _reversal_latest_payment_request(self, bill):
        """Paid Payment Request of `bill` in the selected Payment Order,
        taken from the order line.
        """
        line = self.reversal_order_id.payment_request_line_ids.filtered(
            lambda l: l.bill_id == bill and l.payment_state == "paid")[:1]
        request = line.payment_request_id
        return request

    def _fetch_reversal_bill_details(self, bill):
        """Copy partner, lines and segments from the bill onto the reversal,
        netting off quantities already taken by earlier reversals.
        """

        previous_reversals = bill.payment_reversal_ids.filtered(
            lambda m: m.state == "posted"
        )

        if previous_reversals:
            names_amounts = ", ".join(
                "%s (%s)" % (
                    reversal.name,
                    format_amount(self.env, reversal.amount_total, reversal.currency_id),
                )
                for reversal in previous_reversals
            )
            self.warning_message = _(
                "Bill %(bill)s (%(partner)s) was previously reversed by: "
                "%(names_amounts)s. Remaining quantities are auto-filled.",
                bill=bill.name,
                partner=bill.partner_id.name or "",
                names_amounts=names_amounts,
            )
        else:
            self.warning_message = False

        already_reversed_qty = defaultdict(float)

        for rev_line in previous_reversals.invoice_line_ids:
            if rev_line.product_id:
                already_reversed_qty[rev_line.product_id.id] += rev_line.quantity

        self.partner_id = bill.partner_id
        self.ref = _("Rev:%s") % (
            bill.name or bill.payment_reference or bill.ref or ""
        )

        self.invoice_line_ids = [(5, 0, 0)]

        accountable_lines = bill.invoice_line_ids.filtered(
            lambda line: line.display_type not in ("line_section", "line_note")
        )

        new_lines = self.env["account.move.line"]

        for line in accountable_lines:
            remaining_qty = line.quantity

            if line.product_id:
                remaining_qty -= already_reversed_qty[line.product_id.id]

            if remaining_qty <= 0:
                continue

            line_vals = {
                "product_id": line.product_id.id,
                "name": line.name,
                "quantity": remaining_qty,
                "remaining_qty_to_reverse": remaining_qty,
                "price_unit": line.price_unit,
                "tax_ids": [(6, 0, line.tax_ids.ids)],
                "account_id": (
                    getattr(line, "real_account_id", False) or line.account_id
                ).id,
                "analytic_distribution": line.analytic_distribution,
            }

            new_lines |= self.env["account.move.line"].new(line_vals)

        if accountable_lines and not new_lines:
            self.reversal_payment_request_id = False
            self.reversal_bill_id = False
            self.invoice_line_ids = [(5, 0, 0)]

            return {
                "warning": {
                    "title": _("Nothing Left to Reverse"),
                    "message": _(
                        "This vendor bill has already been fully reversed. "
                        "No remaining quantity is available for reversal."
                    ),
                }
            }

        self.invoice_line_ids |= new_lines
        self.invoice_line_ids._compute_account_id()

        # Segments must be set last - _compute_account_id resets them.
        self.invoice_payment_term_id = bill.invoice_payment_term_id
        self.partner_bank_id = bill.partner_bank_id
        self.bill_type_id = bill.bill_type_id
        self.segment1 = bill.segment1
        self.segment2 = bill.segment2
        self.segment3 = bill.segment3
        self.segment4 = bill.segment4
        self.segment5 = bill.segment5
        self.segment6 = bill.segment6
        self.treasury_type = bill.treasury_type

        # The Payment Request is no longer known (it can cover several bills),
        # so its amount is not a reliable default. Default to the bill's
        # balance left to reverse instead.
        # self.reversal_amount = self.reversal_payment_request_id.amount
        already_reversed = sum(previous_reversals.mapped("amount_total"))
        self.reversal_amount = self._reversal_cap(bill) - already_reversed

    # ------------------------------------------------------------------
    # Amount-driven partial reversal
    # ------------------------------------------------------------------

    def action_apply_reversal_amount(self):
        """Spread `reversal_amount` across the reversal lines pro-rata.

        Quantities are derived from the amount, so a partial payment that is
        not a whole number of units can still be reversed exactly.
        """
        self.ensure_one()

        if not self.is_payment_reversal or not self.reversal_bill_id:
            raise UserError(_("Select a Payment Request to reverse first."))

        lines = self.invoice_line_ids.filtered(
            lambda line: line.display_type not in ("line_section", "line_note")
        )
        if not lines:
            raise UserError(_("There is nothing to reverse on this record."))

        rounding = self.currency_id.rounding or 0.01
        target = self.reversal_amount

        if float_compare(target, 0.0, precision_rounding=rounding) <= 0:
            raise UserError(_("Reversal Amount must be greater than zero."))

        if float_compare(
            target, self.remaining_reversible_amount, precision_rounding=rounding
        ) > 0:
            raise UserError(
                _(
                    "Reversal Amount (%(amount)s) exceeds the remaining "
                    "reversible balance (%(balance)s) of bill %(bill)s.",
                    amount=format_amount(self.env, target, self.currency_id),
                    balance=format_amount(
                        self.env, self.remaining_reversible_amount, self.currency_id
                    ),
                    bill=self.reversal_bill_id.name,
                )
            )

        # Reset each line to its full reversible quantity, then scale.
        for line in lines:
            if line.remaining_qty_to_reverse:
                line.quantity = line.remaining_qty_to_reverse

        full_total = sum(lines.mapped("price_total"))
        if float_is_zero(full_total, precision_rounding=rounding):
            raise UserError(
                _("The reversible lines have a zero total; cannot apply an amount.")
            )

        ratio = target / full_total
        if ratio > 1.0:
            ratio = 1.0

        qty_precision = self.env["decimal.precision"].precision_get(
            "Product Unit of Measure"
        ) or 2
        for line in lines:
            base_qty = line.remaining_qty_to_reverse or line.quantity
            line.quantity = float_round(
                base_qty * ratio, precision_digits=qty_precision
            )

        return True

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------

    # Server-side guard on the stage/request match. Kept for reference - the
    # UI domain is currently relied on instead.
    # @api.constrains("is_payment_reversal", "reversal_payment_request_id", "reversal_stage")
    # def _check_reversal_request_matches_stage(self):
    #     for move in self:
    #         if not move.is_payment_reversal or move.state == "cancel":
    #             continue
    #         if move.state == "posted":
    #             # Already-posted reversals, including older bill-driven ones,
    #             # stay readable and writable.
    #             continue
    #         # if not move.reversal_payment_request_id:
    #         #     raise ValidationError(
    #         #         _("A payment reversal must reference a Payment Request.")
    #         #     )
    #         request = move.reversal_payment_request_id
    #         domain = move._reversal_request_domain(move.reversal_stage)
    #         if not request.filtered_domain(domain):
    #             raise ValidationError(
    #                 _(
    #                     "Payment Request %(name)s is not eligible for a "
    #                     "'%(stage)s' reversal.",
    #                     name=request.display_name,
    #                     stage=dict(
    #                         move._fields["reversal_stage"].selection
    #                     ).get(move.reversal_stage, move.reversal_stage),
    #                 )
    #             )
    #         if move.reversal_bill_id != request.bill_id:
    #             raise ValidationError(
    #                 _(
    #                     "The bill on this reversal does not match the bill of "
    #                     "Payment Request %(name)s.",
    #                     name=request.display_name,
    #                 )
    #             )

    @api.constrains("is_payment_reversal", "reversal_bill_id", "state")
    def _check_pending_reversal(self):
        """Only one reversal at a time may be in progress for a bill."""
        for move in self:
            if not move.is_payment_reversal or not move.reversal_bill_id:
                continue
            if move.state in ("posted", "cancel"):
                continue

            pending_reversals = self.env["account.move"].search([
                ("is_payment_reversal", "=", True),
                ("reversal_bill_id", "=", move.reversal_bill_id.id),
                ("state", "not in", ("posted", "cancel")),
                ("id", "!=", move.id),
            ])
            if pending_reversals:
                raise ValidationError(
                    _(
                        "This bill already has an unposted or uncancelled "
                        "payment reversal: %(names)s. Please post or cancel "
                        "it before creating another reversal for this bill.",
                        names=", ".join(pending_reversals.mapped("name")),
                    )
                )

    @api.constrains(
        "amount_total", "is_payment_reversal", "reversal_bill_id", "state"
    )
    def _check_reversal_amount_within_balance(self):
        """A reversal cannot exceed what is left to reverse on the bill."""
        for move in self:
            if (
                not move.is_payment_reversal
                or not move.reversal_bill_id
                or move.state == "cancel"
            ):
                continue

            rounding = move.currency_id.rounding or 0.01
            if float_compare(
                move.amount_total,
                move.remaining_reversible_amount,
                precision_rounding=rounding,
            ) > 0:
                raise ValidationError(
                    _(
                        "Reversal amount (%(amount)s) exceeds the remaining "
                        "reversible balance (%(balance)s) of bill %(bill)s.",
                        amount=format_amount(
                            self.env, move.amount_total, move.currency_id
                        ),
                        balance=format_amount(
                            self.env,
                            move.remaining_reversible_amount,
                            move.currency_id,
                        ),
                        bill=move.reversal_bill_id.name,
                    )
                )

    # Forces 'Apply Amount' before saving: the document total comes from the
    # lines, so a Reversal Amount typed but never applied would post a
    # different figure. Disabled for now.
    # @api.constrains("reversal_amount", "amount_total", "is_payment_reversal", "state")
    # def _check_reversal_amount_applied(self):
    #     for move in self:
    #         if not move.is_payment_reversal or move.state == "cancel":
    #             continue
    #         if not move.reversal_amount:
    #             continue
    #         rounding = move.currency_id.rounding or 0.01
    #         if float_compare(
    #             move.reversal_amount,
    #             move.amount_total,
    #             precision_rounding=rounding,
    #         ) != 0:
    #             raise ValidationError(
    #                 _(
    #                     "Reversal Amount (%(amount)s) does not match the "
    #                     "bill amount (%(total)s). Please Click Apply Amount.",
    #                     amount=format_amount(
    #                         self.env, move.reversal_amount, move.currency_id
    #                     ),
    #                     total=format_amount(
    #                         self.env, move.amount_total, move.currency_id
    #                     ),
    #                 )
    #             )

    @api.constrains("invoice_date", "is_payment_reversal", "reversal_bill_id")
    def _check_reversal_date_after_bill_date(self):
        """A reversal cannot be dated before the bill it reverses."""
        for move in self:
            if (
                move.is_payment_reversal
                and move.invoice_date
                and move.reversal_bill_id
                and move.reversal_bill_id.invoice_date
                and move.invoice_date < move.reversal_bill_id.invoice_date
            ):
                raise ValidationError(
                    _(
                        "Reversal Date must be greater than Billed Date of "
                        "original bill (%(bill_date)s).",
                        bill_date=move.reversal_bill_id.invoice_date.strftime('%d-%m-%Y'),
                    )
                )

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        """Restrict reversal creation to the initiator group and stamp the
        reversal sequence on save.
        """
        is_initiator = self.env.user.has_group(REVERSAL_INITIATOR_GROUP)
        sequence = self.env["ir.sequence"].sudo()

        for vals in vals_list:
            if not vals.get("is_payment_reversal"):
                continue
            if not is_initiator:
                raise AccessError(
                    _(
                        "Only users in the 'Payment Reversal Initiator' "
                        "group can create payment reversal entries."
                    )
                )
            # Reversal date defaults to today; IFMIS calendar integration
            # will replace this later.
            # vals.setdefault("invoice_date", fields.Date.context_today(self))

            # Number the reversal now, so the journal sequence is never drawn
            # at post time and never left with a gap.
            if vals.get("name", "/") in ("/", "", False):
                sequence_date = vals.get("invoice_date") or vals.get("date")
                # ir_sequence_date resolves %(year)s for plain sequences.
                vals["name"] = sequence.with_context(
                    ir_sequence_date=sequence_date
                ).next_by_code(
                    REVERSAL_SEQUENCE_CODE, sequence_date=sequence_date
                ) or "/"

        moves = super().create(vals_list)
        for move in moves.filtered("is_payment_reversal"):
            bill = move.reversal_bill_id or \
                move.reversal_payment_request_id.bill_id
            if not bill:
                continue
            move.update({
                field: bill[field]
                for field in (
                    "bill_type_id", "segment1", "segment2", "segment3",
                    "segment4", "segment5", "segment6",
                )
                if bill[field] and not move[field]
            })

        return moves

    @api.depends(
        'posted_before', 'state', 'journal_id', 'date', 'move_type',
        'origin_payment_id',
    )
    def _compute_name(self):
        """Keep the reversal's own serial number.

        Base `_compute_name` would redraw a journal number whenever the stored
        name stops matching the move date.
        """
        protected = self.filtered(
            lambda move: move.is_payment_reversal
            and move._origin.name
            and move._origin.name != '/'
        )
        for move in protected:
            move.name = move._origin.name

        super(AccountMove, self - protected)._compute_name()

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def action_post(self):
        """Post, then run the reversal's own side effects."""
        reversals = self.filtered("is_payment_reversal")

        res = super().action_post()

        for move in reversals:
            if move.state != "posted":
                continue
            # move._reconcile_reversal_with_bill()
            if move.reversal_stage == "pre_gl":
                move._release_cash_plan_encumbrance()
                move._cancel_reversed_payment_request()
            move._notify_spending_unit()

        return res

    # def _reconcile_reversal_with_bill(self):
    #     """Match the posted reversal against the bill's payable.
    #     """
    #     self.ensure_one()

    #     bill = self.reversal_bill_id
    #     if not bill or bill.state != "posted" or self.state != "posted":
    #         return False

    #     def open_payable(move):
    #         return move.line_ids.filtered(
    #             lambda line: line.account_id.account_type == "liability_payable"
    #             and not line.reconciled
    #         )

    #     reversal_lines = open_payable(self)
    #     bill_lines = open_payable(bill)
    #     if not reversal_lines or not bill_lines:
    #         return False

    #     reconciled = False
    #     for account in reversal_lines.account_id:
    #         group = (reversal_lines + bill_lines).filtered(
    #             lambda line: line.account_id == account
    #         )
    #         if len(group) > 1:
    #             group.reconcile()
    #             reconciled = True

    #     if reconciled:
    #         self.message_post(
    #             body=_(
    #                 "Reversal reconciled against bill %(bill)s.",
    #                 bill=bill.name,
    #             )
    #         )
    #     return reconciled

    def _cancel_reversed_payment_request(self):
        """pre_gl only: cancel the rejected Payment Request once the reversal
        is posted, so the Spending Unit can raise a new payment on the bill.
        """
        self.ensure_one()

        request = self.reversal_payment_request_id
        if not request or request.state == "canceled":
            return False

        # `action_cancel()` would also cancel the journal entry, which this
        # sub-process must leave posted - so only the request is cancelled.
        if request.move_id and request.move_id.state == "posted":
            request.write({"state": "canceled"})
        else:
            request.action_cancel()

        request.message_post(
            body=_(
                "Payment request cancelled by payment reversal %(name)s.",
                name=self.name,
            )
        )
        return True

    def _release_cash_plan_encumbrance(self):
        """pre_gl only: release the budget and cash plan encumbrance held on
        the bill. Posts a chatter note if the cash plan module is missing.
        """
        self.ensure_one()

        plan_model = self.env.get("cash.limit.release.plan")
        method = "release_payment_allocation"

        if plan_model is None or not hasattr(plan_model, method):
            self.message_post(
                body=_(
                    "Cash plan encumbrance was NOT released automatically: "
                    "the cash plan module does not expose "
                    "<code>cash.limit.release.plan.%s()</code>. Release it "
                    "manually.",
                    method,
                )
            )
            return False

        getattr(plan_model, method)(
            payment=self.reversal_payment_request_id,
            bill=self.reversal_bill_id,
            amount=self.amount_total,
            reversal=self,
        )
        self.message_post(
            body=_(
                "Budget allocation and cash plan encumbrance of %(amount)s "
                "released for bill %(bill)s.",
                amount=format_amount(self.env, self.amount_total, self.currency_id),
                bill=self.reversal_bill_id.name,
            )
        )
        return True

    # Groups notified alongside the Spending Unit when a reversal is posted.
    _REVERSAL_NOTIFY_GROUP_XMLIDS = (
        "tbip_payment_processing.group_payment_reversal_initiator",
        "tbip_payment_processing.group_payment_reversal_approver",
    )

    def _reversal_segment_and_parents(self, segment):
        """The bill's segment1 together with every parent, so a user allowed
        only on a parent organisation is still notified.
        """
        segments = segment
        parent = segment.parent_id
        while parent:
            segments |= parent
            parent = parent.parent_id
        return segments

    #     def _reversal_notify_groups(self, bill):
    #         """Reversal Initiator and Approver plus the treasury group that owns
    #         the bill, resolved the same way `tbip_bill_processing` does through
    #         `_get_responsible_processing_group`.
    #         """
    #         groups = self.env["res.groups"]
    #
    #         for xmlid in self._REVERSAL_NOTIFY_GROUP_XMLIDS:
    #             groups |= self.env.ref(xmlid, raise_if_not_found=False) or groups
    #
    #         if bill and hasattr(bill, "_get_responsible_processing_group"):
    #             groups |= bill._get_responsible_processing_group()
    #
    #         return groups

    def _reversal_source_payment(self):
        """Original outbound payment of the reversed bill: the Payment Request
        picked on the Debit Note, else the payment reconciled with the bill.
        """
        self.ensure_one()
        if self.reversal_payment_request_id:
            return self.reversal_payment_request_id
        return self.reversal_bill_id._get_reconciled_payments().filtered(
            lambda p: p.payment_type == "outbound"
        )[:1]

    def _reversal_notify_partners(self):
        """Spending Unit: whoever raised the bill and the payment request.
        Processing side: only the users who did the tier review (`done_by`)
        on this debit note.
        """
        self.ensure_one()

        request = self.reversal_payment_request_id
        bill = self.reversal_bill_id

        partners = self.env["res.partner"]
        if bill and bill.create_uid:
            partners |= bill.create_uid.partner_id
        if request and request.create_uid:
            partners |= request.create_uid.partner_id

        # Only the users who actually reviewed (approved / rejected) this
        # debit note in tier validation, not every member of the groups.
        reviewers = self.review_ids.mapped("done_by").filtered("active")
        partners |= reviewers.partner_id

        return partners

    def _notify_spending_unit(self):
        """Tell the Spending Unit and the processing groups that the payment
        was reversed: chatter on the bill and the request, a transient popup
        for whoever is connected, and a Discuss > Inbox message that keeps the
        notice available to everyone afterwards.
        """
        self.ensure_one()

        request = self.reversal_payment_request_id
        bill = self.reversal_bill_id
        amount = format_amount(self.env, self.amount_total, self.currency_id)

        if self.reversal_stage == "pre_gl":
            message = _(
                "%(reversal_no)s: payment request %(payment_no)s for "
                "%(vendor)s on bill %(bill_no)s (%(amount)s) has been "
                "cancelled. Budget and cash plan released - a new payment "
                "can be raised.",
                reversal_no=self.name,
                payment_no=request.name or "",
                vendor=self.partner_id.name or bill.partner_id.name or "",
                bill_no=bill.name or "",
                amount=amount,
            )
        else:
            message = _(
                "%(reversal_no)s: debit note of %(amount)s raised against "
                "bill %(bill_no)s for %(vendor)s (payment request "
                "%(payment_no)s). Expense reversed from the General and "
                "Budgeting Ledgers.",
                reversal_no=self.name,
                amount=amount,
                bill_no=bill.name or "",
                vendor=self.partner_id.name or bill.partner_id.name or "",
                payment_no=request.name or "",
            )

        title = _("Payment Reversal Posted")

        partners = self._reversal_notify_partners()

        # Transient popup for whoever happens to be connected. It is not
        # sticky: the Inbox message below is what makes the notice durable,
        # so the popup clears itself instead of waiting to be dismissed.
        for partner in partners:
            self.env["bus.bus"]._sendone(
                partner,
                "simple_notification",
                {
                    "title": title,
                    "message": message,
                    "type": "warning",
                    "sticky": False,
                },
            )

        if bill:
            bill.message_post(
                body=message,
                subject=title,
                message_type="notification",
            )

        if request:
            request.message_post(
                body=message,
                subject=title,
                message_type="notification",
            )

        # Discuss > Inbox for every recipient. `reversal_force_inbox` keeps
        # users who handle notifications by email out of the mail queue: a
        # reversal is internal workflow, not correspondence.
        if partners:
            self.with_context(reversal_force_inbox=True).message_notify(
                partner_ids=partners.ids,
                subject=title,
                body=message,
                record_name=self.name,
            )

        return True

    def _notify_get_recipients(self, message, msg_vals, **kwargs):
        """Route the reversal notification to Inbox for every recipient.

        Odoo picks inbox or email per user preference; under
        `reversal_force_inbox` the reversal notice always lands in Inbox.
        """
        recipients = super()._notify_get_recipients(message, msg_vals, **kwargs)

        if self.env.context.get("reversal_force_inbox"):
            for recipient in recipients:
                recipient["notif"] = "inbox"

        return recipients

    def action_register_payment(self):
        """Debit Note (in_refund): wizard title Receipt instead of Pay."""
        action = super().action_register_payment()
        if self and all(move.move_type == "in_refund" for move in self):
            action["name"] = _("Receipt")
        return action

    def action_open_payment_reversal(self):
        """Smart button: the reversal(s) raised against this bill."""
        self.ensure_one()

        form_view_id = self.env.ref(
            "tbip_payment_processing.view_move_form_tbip_payment_reversal"
        ).id
        list_view_id = self.env.ref("account.view_invoice_tree").id

        existing_reversals = self.env["account.move"].search([
            ("is_payment_reversal", "=", True),
            ("reversal_bill_id", "=", self.id),
        ])

        # Read-only: the smart button is for looking at reversals already
        action = {
            "name": _("Payment Reversal"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "target": "current",
            "domain": [("id", "in", existing_reversals.ids)],
            "context": {
                "create": False,
                "edit": False,
                "delete": False,
            },
        }

        if len(existing_reversals) > 1:
            action["views"] = [(list_view_id, "list"), (form_view_id, "form")]
        else:
            action["views"] = [(form_view_id, "form")]
            action["res_id"] = existing_reversals.id

        return action

    def _get_move_display_name(self, show_ref=False):
        """Draft vendor credit notes are called Debit Notes by the business."""
        name = super()._get_move_display_name(show_ref=show_ref)
        if self.state == "draft" and self.move_type == "in_refund":
            name = name.replace(
                _("Draft Vendor Credit Note"), _("Draft Debit Note"), 1
            )
        return name

    def _creation_message(self):
        if self.move_type == "in_refund" and self.is_invoice(include_receipts=True):
            return _("Debit Note Created")
        return super()._creation_message()

    def action_open_debit_note_cancel_wizard(self):
        self.ensure_one()
        if self.move_type != "in_refund" or self.state != "draft":
            raise UserError(_("Only a draft Debit Note can be cancelled here."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Cancel Debit Note"),
            "res_model": "debit.note.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_move_id": self.id},
        }
