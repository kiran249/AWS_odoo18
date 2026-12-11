from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero


class PaymentOrder(models.Model):

    _name = "payment.order"
    _inherit = ["payment.order", "tier.validation"]

    _state_from = ["draft", "pending_approval", "approved"]

    SETTLED_BANK_STATUSES = ('paid', 'rejected', 'cancelled', 'bounced')

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    move_history_ids = fields.One2many(
        "history.move",
        "payment_order_id",
        string="History",
    )

    validate_label = fields.Char(compute="_compute_tier_labels",translate=True)
    reject_label = fields.Char(compute="_compute_tier_labels",translate=True)
    forward_label = fields.Char(compute="_compute_tier_labels",translate=True)
    return_label = fields.Char(compute="_compute_tier_labels",translate=True)

    def _segments_match(self, tier):
        """Override to ignore segments for payment order since we have segment1 as many2many field."""
        return True

    @api.depends("review_ids", "review_ids.reviewer_id", "review_ids.definition_id")
    def _compute_tier_labels(self):
        user = self.env.user

        for record in self:
            reviews = record.review_ids.filtered(
                lambda r: r.reviewer_id == user
            )

            tier_def = (
                reviews[:1].definition_id
                or record.review_ids[:1].definition_id
            )

            if tier_def:
                record.validate_label = (
                    tier_def.validate_button_label or "Validate"
                )
                record.reject_label = (
                    tier_def.reject_button_label or "Reject"
                )
                record.forward_label = (
                    tier_def.forward_button_label or "Forward"
                )
                record.return_label = (
                    tier_def.return_button_label or "Return"
                )
            else:
                record.validate_label = "Validate"
                record.reject_label = "Reject"
                record.forward_label = "Forward"
                record.return_label = "Return"

    
    def action_approve_all_payment_requests(self):
        self.ensure_one()

        # lines_to_approve = self.payment_request_line_ids.filtered(
        #     lambda l: l.state == 'pending_approval'
        # )

        lines_to_approve = self.payment_request_line_ids.filtered(
                                lambda l: (
                                    l.payment_request_id.treasury_type == self.treasury_type
                                    and l.payment_request_id.state == "pending_approval"
                                    and (
                                        not self.segment1
                                        or l.payment_request_id.segment1 in self.segment1
                                    )
                                    and (
                                        not self.payment_mode
                                        or l.payment_request_id.payment_mode == self.payment_mode
                                    )
                                    and (
                                        not self.treasury_bank_id
                                        or l.payment_request_id.journal_id == self.treasury_bank_id
                                    )
                                )
                            )

        if not lines_to_approve:
            raise UserError(_("There are no payment requests under pending."))

        for line in lines_to_approve:
            if line.payment_request_id:
                has_comment = True
                line.payment_request_id.validate_tier(has_comment)

    
    def action_reject_all_payment_requests(self):
        self.ensure_one()

        lines_to_reject = self.payment_request_line_ids.filtered(
                                lambda l: (
                                    l.payment_request_id.treasury_type == self.treasury_type
                                    and l.payment_request_id.state == "pending_approval"
                                    and (
                                        not self.segment1
                                        or l.payment_request_id.segment1 in self.segment1
                                    )
                                    and (
                                        not self.payment_mode
                                        or l.payment_request_id.payment_mode == self.payment_mode
                                    )
                                    and (
                                        not self.treasury_bank_id
                                        or l.payment_request_id.journal_id == self.treasury_bank_id
                                    )
                                )
                            )

        if not lines_to_reject:
            raise UserError(_("There are no payment requests under pending."))

        for line in lines_to_reject:
            if line.payment_request_id:
                has_comment = True
                line.payment_request_id.reject_tier(has_comment)

    # def _check_cash_limit_release_plan_for_payment_orders(self):
    #     """Update payment sub-status based on available cash limit."""

    #     sub_status_model = self.env['sub.status']
    #     current_model = self.env['ir.model']._get(self._name)

    #     waiting_status = sub_status_model.search([
    #         ('status_type', '=', 'waiting'),('model_ids', 'in', current_model.id)
    #     ], limit=1)

    #     ready_status = sub_status_model.search([
    #         ('status_type', '=', 'ready'),('model_ids', 'in', current_model.id)
    #     ], limit=1)

    #     """Validate Cash Limit Release Plan before posting an outbound payment."""
    #     for rec in self:
    #         # if rec.payment_type != 'outbound' or not rec.segment1:
    #         #     continue

    #         payment_date = rec.date

    #         release_line = self.env['cash.release.t2.line'].search([
    #             ('segment1', '=', rec.segment1.id),
    #             ('release_id.state', '=', 'approved'),
    #             ('release_id.date_from', '<=', payment_date),
    #             ('release_id.date_to', '>=', payment_date),
    #         ], limit=1)

    #         if not release_line:
    #             raise UserError(_(
    #                 "Cannot post payment! No approved Cash Sub-Allocation line "
    #                 "found for organisation '%s' on %s."
    #             ) % (rec.segment1.name, payment_date))

    #         available = release_line.available_payment_amount

    #         total_amount = self.total_amount

    #         if total_amount > available:
    #             raise UserError(_(
    #                 "Cannot post payment! The payment amount (%s) exceeds the "
    #                 "available Cash Limit Balance (%s) for the period %s to %s."
    #             ) % (total_amount, available, release_line.release_id.date_from, release_line.release_id.date_to))

    #         # payments = self.search([
    #         #     ('state', '=', 'approved'),
    #         #     ('segment1', '=', rec.segment1.id),
    #         #     ('date', '>=', release_plan.date_from),
    #         #     ('date', '<=', release_plan.date_to),
    #         # ])

            

    #         if total_amount <= available:
    #             rec.sub_status_id = ready_status
    #         else:
    #             rec.sub_status_id = waiting_status


    def _check_cash_limit_release_plan_for_payment_orders(self):
        """Assign ready/waiting to payment orders based on the live GL balance of
        each order's treasury journal (treasury_bank_id), FCFS by date. Orders that
        share a journal draw down a running balance so we never over-commit it."""
        if not self:
            return

        sub_status_model = self.env['sub.status']
        current_model = self.env['ir.model']._get(self._name)

        waiting_status = sub_status_model.search([
            ('status_type', '=', 'waiting'), ('model_ids', 'in', current_model.id),
        ], limit=1)
        ready_status = sub_status_model.search([
            ('status_type', '=', 'ready_to_process'), ('model_ids', 'in', current_model.id),
        ], limit=1)

        remaining_by_journal = {}   # journal_id -> running available GL balance
        blocked_journals = set()    # once one order waits, later ones on that journal wait too

        for order in self.sorted(key=lambda o: (o.date, o.id)):   # FCFS
            journal = order.treasury_bank_id
            if not journal:
                order.sub_status_id = waiting_status
                continue

            if journal.id not in remaining_by_journal:
                remaining_by_journal[journal.id] = self._get_journal_gl_balance(journal, ready_status)

            if journal.id in blocked_journals:
                order.sub_status_id = waiting_status
                continue

            if order.total_amount <= remaining_by_journal[journal.id]:
                order.sub_status_id = ready_status
                remaining_by_journal[journal.id] -= order.total_amount
            else:
                order.sub_status_id = waiting_status
                blocked_journals.add(journal.id)


    def _get_journal_gl_balance(self, journal, ready_status):
        """Live GL balance of the journal's bank/cash account, less amounts already
        committed by ready-but-not-yet-processed orders on the same journal."""
        account = journal.default_account_id
        if not account:
            return 0.0   # journal has no GL account configured -> nothing available

        results = self.env['account.move.line']._read_group(
            domain=[
                ('account_id', '=', account.id),
                ('parent_state', '=', 'posted'),
                ('company_id', '=', journal.company_id.id),
            ],
            aggregates=['balance:sum'],
        )
        gl_balance = (results[0][0] or 0.0) if results else 0.0

        # Orders already ready on this journal but not yet processed are still
        # sitting in the GL, so the raw balance overstates what's free. Subtract them.
        committed = self.search([
            ('id', 'not in', self.ids),
            ('treasury_bank_id', '=', journal.id),
            ('sub_status_id', '=', ready_status.id),
        ])
        return gl_balance - sum(committed.mapped('total_amount'))
    

    def _check_cash_release_limit(self):
        self.ensure_one()
        # Cash Release Plan applies only to the Consolidated Fund
        if not self.segment2.is_consolidated_fund:
            return

        line = self.cash_release_line_id
        if not line:
            raise UserError(_(
                "No approved cash release limit found for %(unit)s on %(date)s.",
                unit=self.segment1.display_name or '', date=self.date,
            ))

        # other consolidated-fund orders on the SAME release line, committed
        # here (pending or approved) but not yet settled by the bank
        pending_orders = self.env['payment.order'].search([
            ('id', '!=', self.id),
            ('segment1', '=', self.segment1.id),
            ('segment2.is_consolidated_fund', '=', True),
            ('cash_release_line_id', '=', line.id),
            ('state', 'in', ('pending_approval', 'approved')),
        ])

        # only payments still live and not yet paid count as in-flight commitment
        pending_lines = pending_orders.payment_request_line_ids.filtered(
            lambda l: l.payment_request_id.payment_state
            not in ('paid', 'rejected', 'on_hold', 'issued')
        )
        committed_in_flight = sum(pending_lines.mapped('amount'))

        projected_total = self.total_amount + committed_in_flight

        sub_status_model = self.env['sub.status']
        current_model = self.env['ir.model']._get(self._name)

        if float_compare(projected_total, line.available_payment_amount, precision_rounding=self.currency_id.rounding) > 0:
            fmt = self.currency_id.format
            unit = self.segment1.display_name or ''

            waiting_status = sub_status_model.search([('status_type', '=', 'waiting'), ('model_ids', 'in', current_model.id),], limit=1)
            self.sub_status_id = waiting_status

            if float_is_zero(committed_in_flight, precision_rounding=self.currency_id.rounding):

                raise UserError(_(
                    "This order (%(this)s) exceeds the available cash release limit "
                    "(%(avail)s) for %(unit)s.",
                    this=fmt(self.total_amount),
                    avail=fmt(line.available_payment_amount), unit=unit,
                ))
            
            raise UserError(_(
                "This order (%(this)s) plus %(pending)s already committed this week "
                "exceeds the available cash release limit (%(avail)s) for %(unit)s.",
                this=fmt(self.total_amount), pending=fmt(committed_in_flight),
                avail=fmt(line.available_payment_amount), unit=unit,
            ))
        else:
            ready_status = sub_status_model.search([('status_type', '=', 'ready_to_process'), ('model_ids', 'in', current_model.id),], limit=1)
            self.sub_status_id = ready_status


# ------------------------------------------------------------cash release checking methods----------------------------------------


    # def action_approve(self):
    #     to_approve = self.filtered(lambda o: o.state != "approved")
    #     if not to_approve:
    #         return True
    #     to_approve._check_cash_release_limit()
    #     to_approve.sudo().write({"state": "approved"})
        # to_approve.action_approve_all_payment_requests()
        # to_approve._check_cash_limit_release_plan_for_payment_orders()
        # return True


    # -----------------------helpers-------------------------------

    cash_check_date = fields.Date(string="Last Cash Check", copy=False, readonly=True)

    cash_wait_reason = fields.Char(string="Waiting Reason", copy=False, readonly=True)


    def _get_sub_status(self, status_type):
        model = self.env['ir.model']._get(self._name)
        status = self.env['sub.status'].search([
            ('status_type', '=', status_type),
            ('model_ids', 'in', model.id),
        ], limit=1)
        if not status:
            raise UserError(_("Sub-status '%s' is not configured for Payment Orders.", status_type))
        return status

    def _find_release_line(self, check_date):
        self.ensure_one()
        return self.env['cash.release.t2.line'].search([
            ('segment1', '=', self.segment1.id),
            ('release_id.state', '=', 'approved'),
            ('release_id.date_from', '<=', check_date),
            ('release_id.date_to', '>=', check_date),
        ], limit=1)
    
    def _set_cash_waiting(self, waiting, reason, check_date):
        self.ensure_one()
        changed = self.sub_status_id != waiting or self.cash_wait_reason != reason
        self.write({
            'sub_status_id': waiting.id,
            'cash_release_line_id': False,
            'cash_wait_reason': reason,
            'cash_check_date': check_date,
        })
        if changed:  # avoid a chatter message on every daily recheck
            self.message_post(body=_("Waiting for cash release: %s", reason))

    def _get_reserved_on_line(self, line):
        """Amount reserved on `line` by OTHER Ready orders not yet settled by the bank."""
        self.ensure_one()
        orders = self.search([
            ('id', '!=', self.id),
            ('state', '=', 'approved'),
            ('cash_release_line_id', '=', line.id),
        ])
        live = orders.payment_request_line_ids.filtered(
            lambda l: l.payment_request_id.payment_state not in self.SETTLED_BANK_STATUSES)
        return sum(live.mapped('amount'))


    # ---------- core ---------------------------------------------

    def _try_reserve_cash(self, check_date=None):
        """Set each order Ready (reserving cash) or Waiting, based on the cash
        release available on check_date (default: today)."""
        ready = self._get_sub_status('ready_to_process')
        waiting = self._get_sub_status('waiting')
        # check_date = check_date or fields.Date.context_today(self)
        check_date = self.date

        for order in self:
            if not order.segment2.is_consolidated_fund:
                order.write({'sub_status_id': ready.id, 'cash_wait_reason': False,
                             'cash_check_date': check_date})
                continue

            line = order._find_release_line(check_date)
            if not line:
                order._set_cash_waiting(waiting, _(
                    "No approved cash release plan for %(unit)s on %(date)s.",
                    unit=order.segment1.display_name or '', date=check_date), check_date)
                continue

            available = line.available_payment_amount - order._get_reserved_on_line(line)
            fmt = order.currency_id.format

            if float_compare(order.total_amount, available,
                             precision_rounding=order.currency_id.rounding) <= 0:
                order.write({
                    'sub_status_id': ready.id,
                    'cash_release_line_id': line.id,
                    'cash_wait_reason': False,
                    'cash_check_date': check_date,
                })
                order.message_post(body=_(
                        "Cash : %(amount)s is available on the %(period)s cash release for %(unit)s. Ready to process.",
                        amount=fmt(order.total_amount),
                        period="%s → %s" % (line.release_id.date_from, line.release_id.date_to),
                        unit=order.segment1.display_name or '',
                    ))
            else:
                order._set_cash_waiting(waiting, _(
                    "Order %(amount)s exceeds available cash release %(avail)s.",
                    amount=fmt(order.total_amount), avail=fmt(max(available, 0.0))),
                    check_date)
        return True
    
    def action_approve(self):
        to_approve = self.filtered(lambda o: o.state != 'approved')
        if not to_approve:
            return True
        # for order in to_approve:
        #     order._check_earmarked_fund_balance()   # block approval if bank balance is insufficient
        to_approve.sudo().write({'state': 'approved'})
        for order in to_approve.sorted('id'):   # one by one: each reservation counts for the next
            order.sudo()._try_reserve_cash()
        return True
    
    def action_recheck_cash(self):
        """Manual button on waiting orders."""
        waiting = self._get_sub_status('waiting')
        for order in self.filtered(lambda o: o.state == 'approved' and o.sub_status_id == waiting):
            order.sudo()._try_reserve_cash()
        return True
    

    # -------------------------cron method------------------------------

    @api.model
    def _cron_recheck_waiting_orders(self, segment_ids=None):
        """Daily job, and called when a cash release plan is approved(this feature not done as of now- T05 involved)."""
        waiting = self._get_sub_status('waiting')
        domain = [('state', '=', 'approved'), ('sub_status_id', '=', waiting.id)]
        if segment_ids:
            domain.append(('segment1', 'in', segment_ids))
        for order in self.search(domain, order='write_date asc, id asc'):  # FIFO
            order._try_reserve_cash()
        return True

    # def action_reset_to_draft(self, reject_all=False):
    #     reject_all_payment_requests = reject_all
    #     for rec in self:
    #         if rec.state not in ["approved", "pending_approval"] and not reject_all_payment_requests:
    #             raise UserError(
    #                 _(
    #                     "Only Payment Orders in 'Approved' or 'Pending Approval' state can be reset to Draft."
    #                 )
    #             )
    #         self.action_reject_all_payment_requests()
    #         rec.sudo().write({"state": "draft"})
    #     return True

    def action_reset_to_draft(self):
        if self._name == "payment.order":
            for rec in self:
                if rec.state != 'pending_approval':
                    raise UserError("Only Payment Orders in 'Pending Approval' state can be reset to Draft stage.")
                rec.sudo().write({'state':'draft'})
        return True
    
    def _reject_lines_and_return_bills(self, reason=None):
        """Apply the per-line rejection to every line, and tag each bill as
        returned for correction."""
        self.ensure_one()
        lines = self.payment_request_line_ids
        bills = lines.mapped("bill_id")              # capture before lines are removed
        for line in lines:
            line.action_reject_line()                # <-- your existing per-line reject
        self._tag_bills_for_correction(bills, reason=reason)

    def _tag_bills_for_correction(self, bills, reason=None):
        tag = self.env.ref(
            "tbip_payment_processing.tag_payment_rejected",   # "Payment Rejected by reviewer"
            raise_if_not_found=False,
        )
        if not tag:   # fallback if the data record was removed
            Tag = self.env["bill.correction.tag"]
            tag = Tag.search([("name", "=", "Payment Rejected by reviewer")], limit=1) \
                or Tag.create({"name": "Payment Rejected by reviewer"})
        for bill in bills:
            bill.correction_tag_ids = [(4, tag.id)]
            if reason:
                bill.message_post(body=_("Payment rejected by reviewer: %s", reason))
        bills.set_rejected_sub_status()   # <-- sub status reject for all bills
