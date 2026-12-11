from odoo import fields, models, api, _
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero

class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)

        for rec in self:
            if rec._name == "payment.order":
                rec._create_payment_order_history_entry(
                    pending_reviews,
                    status="approved",
                )

        return res

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "payment.order":
                rec._create_payment_order_history_entry(
                    pending_reviews,
                    status="rejected",
                )

        return res
    
    # def reject_tier(self,has_comment=False):
    #     self.ensure_one()
    #     if has_comment:
    #         self.has_comment = False
    #     return super().reject_tier()

    def reject_tier(self, has_comment=False):
        self.ensure_one()
        if self._name == 'payment.order':
            # interactive click -> ask scope first; the wizard re-calls us with the flag set
            if not self.env.context.get("reject_confirmed"):
                return {
                    "type": "ir.actions.act_window",
                    "name": _("Reject Payment Order"),
                    "res_model": "payment.order.reject.wizard",
                    "view_mode": "form",
                    "target": "new",
                    "context": {"default_order_id": self.id},
                }
            if has_comment:
                self.has_comment = False
        return super().reject_tier()

    def _create_payment_order_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    "payment_order_id": rec.id,
                    "sequence": next_sequence,
                    "requested_by": review.requested_by.id,
                    "description": review.definition_id.name,
                    "status": status,
                    "todo_by": review.reviewer_id.id,
                    "done_by": self.env.user.id,
                    "validation_date": fields.Datetime.now(),
                    "comment": review.comment or "",
                })
                next_sequence += 1

    def _tier_exception_models(self):
        res = super()._tier_exception_models()
        return res | {'payment.order'}
    
    def check_lines(self):
        if not self.payment_request_line_ids:
            raise UserError(_("There are no payment requests under pending."))
        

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
            lambda l: l.payment_request_id.bank_payment_status
            not in ('paid', 'rejected', 'on_hold', 'issued')
        )
        committed_in_flight = sum(pending_lines.mapped('amount'))

        projected_total = self.total_amount + committed_in_flight

        if float_compare(projected_total, line.available_payment_amount, precision_rounding=self.currency_id.rounding) > 0:
            fmt = self.currency_id.format
            unit = self.segment1.display_name or ''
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


    def request_validation(self):
        res = super().request_validation()

        for rec in self:
            if rec._name == "payment.order":
                rec.check_lines()
                rec._check_payment_mode_when_lines()
                # rec._check_earmarked_fund_balance()
                # if self.env.company.enable_cash_plan_control and rec.segment2.is_consolidated_fund:
                #     rec._check_cash_release_limit()
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
                    rec._create_payment_order_history_entry_request()

        return res

    def _create_payment_order_history_entry_request(self):
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "payment_order_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def restart_validation(self):
        res = super().restart_validation()

        for rec in self:
            if rec._name == "payment.order":
                rec._create_payment_order_history_entry_restart()

                if rec.state != "draft":
                    SubStatus = self.env['sub.status']
                    active_sub_status = SubStatus.search([
                        ('status_type', '=', 'new'),
                        ('model_ids.model', '=', rec._name),
                    ], limit=1)
                    rec.sudo().write({"state": "draft","sub_status_id":active_sub_status.id if active_sub_status else False})

        return res

    def _create_payment_order_history_entry_restart(self):
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "payment_order_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        res = super()._get_history_relation_field(model)

        if model == "payment.order":
            return "payment_order_id"

        return res