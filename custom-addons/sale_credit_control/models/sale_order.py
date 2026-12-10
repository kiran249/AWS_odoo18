from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from .res_partner import CREDIT_MANAGER_GROUP


class SaleOrder(models.Model):
    _inherit = "sale.order"

    credit_check_state = fields.Selection(
        [
            ("ok", "OK"),
            ("warning", "Near Limit"),
            ("blocked", "Blocked"),
            ("approved", "Approved"),
        ],
        string="Credit Check",
        compute="_compute_credit_check",
    )
    credit_check_message = fields.Text(compute="_compute_credit_check")
    credit_approval_requested = fields.Boolean(copy=False, readonly=True)
    credit_approved_by_id = fields.Many2one(
        "res.users", string="Credit Approved By", copy=False, readonly=True, tracking=True)
    credit_approved_date = fields.Datetime(
        string="Credit Approved On", copy=False, readonly=True)
    credit_approved_amount = fields.Monetary(
        string="Approved Amount", copy=False, readonly=True,
        help="Approval stays valid only while the order total does not exceed this amount.")

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _credit_amount_company_currency(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        date = fields.Date.to_date(self.date_order) or fields.Date.context_today(self)
        return self.currency_id._convert(
            self.amount_total, company.currency_id, company, date)

    def _get_credit_blocking_reasons(self):
        self.ensure_one()
        if not self.partner_id:
            return []
        company = self.company_id or self.env.company
        return self.partner_id._get_credit_blocking_reasons(
            company=company, extra_amount=self._credit_amount_company_currency())

    def _is_credit_approved(self):
        self.ensure_one()
        return bool(self.credit_approved_by_id) and float_compare(
            self.amount_total, self.credit_approved_amount,
            precision_rounding=self.currency_id.rounding or 0.01) <= 0

    @api.depends("partner_id", "amount_total", "currency_id", "state",
                 "credit_approved_by_id", "credit_approved_amount")
    def _compute_credit_check(self):
        for order in self:
            order.credit_check_state = "ok"
            order.credit_check_message = False
            if order.state not in ("draft", "sent") or not order.partner_id:
                continue
            reasons = order._get_credit_blocking_reasons()
            if reasons:
                if order._is_credit_approved():
                    order.credit_check_state = "approved"
                    order.credit_check_message = _(
                        "Credit approved by %(user)s on %(date)s.",
                        user=order.credit_approved_by_id.name,
                        date=fields.Datetime.to_string(order.credit_approved_date))
                else:
                    order.credit_check_state = "blocked"
                    order.credit_check_message = "\n".join("• " + r for r in reasons)
                continue
            company = order.company_id or self.env.company
            partner = order.partner_id.commercial_partner_id
            vals = partner._credit_control_values(company)
            limit = vals["limit"]
            if limit > 0:
                after = vals["receivable"] + vals["open_orders"] + \
                    order._credit_amount_company_currency()
                pct = after / limit * 100.0
                if pct >= (company.credit_warning_threshold or 100.0):
                    order.credit_check_state = "warning"
                    order.credit_check_message = _(
                        "After this order the customer will have used %(pct)s%% "
                        "of their credit limit.", pct=round(pct))

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------
    def _credit_should_skip_check(self):
        # Portal/public users (customer signing or paying online) are never
        # blocked: the salesperson already sent them the quotation.
        return self.env.context.get("skip_credit_check") or not self.env.user._is_internal()

    def action_confirm(self):
        if not self._credit_should_skip_check():
            for order in self:
                reasons = order._get_credit_blocking_reasons()
                if reasons and not order._is_credit_approved():
                    raise UserError(_(
                        "Order %(order)s cannot be confirmed because of the "
                        "customer's credit situation:\n\n%(reasons)s\n\n"
                        "Click 'Request Credit Approval' to ask a Credit Manager.",
                        order=order.name,
                        reasons="\n".join("• " + r for r in reasons)))
        return super().action_confirm()

    def action_credit_request_approval(self):
        group = self.env.ref(CREDIT_MANAGER_GROUP)
        for order in self:
            reasons = order._get_credit_blocking_reasons()
            if not reasons:
                continue
            managers = group.users.filtered(
                lambda u: u.active and order.company_id in u.company_ids
                and u._is_internal() and u != self.env.user)
            note = _("Credit approval requested for %(order)s (%(amount)s):<br/>%(reasons)s",
                     order=order.name,
                     amount=order.amount_total,
                     reasons="<br/>".join(reasons))
            for manager in managers:
                order.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=_("Credit approval needed"),
                    note=note,
                    user_id=manager.id,
                )
            order.message_post(body=_(
                "Credit approval requested by %(user)s.\n%(reasons)s",
                user=self.env.user.name, reasons="\n".join(reasons)))
            order.credit_approval_requested = True
        return True

    def action_credit_approve(self):
        if not self.env.user.has_group(CREDIT_MANAGER_GROUP):
            raise AccessError(_("Only Credit Managers can approve orders over credit."))
        summary = _("Credit approval needed")
        for order in self:
            order.write({
                "credit_approved_by_id": self.env.user.id,
                "credit_approved_date": fields.Datetime.now(),
                "credit_approved_amount": order.amount_total,
            })
            order.message_post(body=_(
                "Credit approved by %(user)s for an amount up to %(amount)s %(cur)s.",
                user=self.env.user.name, amount=order.amount_total,
                cur=order.currency_id.name))
            order.activity_ids.filtered(
                lambda a: a.summary == summary).sudo().unlink()
        return True

    def write(self, vals):
        if "partner_id" in vals:
            vals = dict(vals, credit_approved_by_id=False, credit_approved_date=False,
                        credit_approved_amount=0.0, credit_approval_requested=False)
        return super().write(vals)
