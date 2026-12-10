from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools.misc import formatLang

CREDIT_MANAGER_GROUP = "sale_credit_control.group_credit_manager"


class ResPartner(models.Model):
    _inherit = "res.partner"

    # --- Stored fields -------------------------------------------------------
    credit_hold = fields.Boolean(
        string="Credit Hold",
        copy=False,
        tracking=True,
        help="Block every new sales order for this customer until released "
             "by a Credit Manager.",
    )
    credit_hold_reason = fields.Char(string="Hold Reason", copy=False, tracking=True)

    # --- Computed (live) fields ---------------------------------------------
    credit_currency_id = fields.Many2one(
        "res.currency", compute="_compute_credit_control")
    credit_limit_effective = fields.Monetary(
        string="Effective Credit Limit", currency_field="credit_currency_id",
        compute="_compute_credit_control",
        help="Credit limit set in the Invoicing tab (requires 'Sales Credit "
             "Limit' to be enabled in Invoicing settings). 0 means no limit.")
    credit_receivable = fields.Monetary(
        string="Open Receivables", currency_field="credit_currency_id",
        compute="_compute_credit_control")
    credit_open_orders = fields.Monetary(
        string="Uninvoiced Orders", currency_field="credit_currency_id",
        compute="_compute_credit_control")
    credit_exposure = fields.Monetary(
        string="Total Exposure", currency_field="credit_currency_id",
        compute="_compute_credit_control")
    credit_available = fields.Monetary(
        string="Available Credit", currency_field="credit_currency_id",
        compute="_compute_credit_control")
    credit_usage_pct = fields.Float(
        string="Credit Used (%)", compute="_compute_credit_control")
    credit_overdue_amount = fields.Monetary(
        string="Overdue Amount", currency_field="credit_currency_id",
        compute="_compute_credit_control")
    credit_overdue_days = fields.Integer(
        string="Oldest Overdue (days)", compute="_compute_credit_control")
    credit_status = fields.Selection(
        [
            ("ok", "OK"),
            ("warning", "Near Limit"),
            ("exceeded", "Limit Exceeded"),
            ("overdue", "Overdue Invoices"),
            ("hold", "On Hold"),
        ],
        string="Credit Status",
        compute="_compute_credit_control",
    )

    # -------------------------------------------------------------------------
    # Core computation
    # -------------------------------------------------------------------------
    def _credit_control_values(self, company=None):
        """Return fresh (non-cached) credit figures for the commercial entity,
        expressed in the company currency."""
        self.ensure_one()
        company = company or self.env.company
        currency = company.currency_id
        vals = {
            "currency": currency,
            "limit": 0.0,
            "receivable": 0.0,
            "open_orders": 0.0,
            "overdue": 0.0,
            "overdue_days": 0,
            "hold": False,
            "hold_reason": False,
        }
        commercial = self.commercial_partner_id._origin
        if not commercial.id:
            return vals

        commercial_su = commercial.with_company(company).sudo()
        vals["hold"] = commercial_su.credit_hold
        vals["hold_reason"] = commercial_su.credit_hold_reason
        if company.account_use_credit_limit:
            vals["limit"] = commercial_su.credit_limit or 0.0

        today = fields.Date.context_today(self)
        aml_domain = [
            ("partner_id", "child_of", commercial.id),
            ("company_id", "=", company.id),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
        ]
        lines = self.env["account.move.line"].sudo().search(aml_domain)
        vals["receivable"] = sum(lines.mapped("amount_residual"))

        cutoff = today - timedelta(days=company.credit_overdue_grace_days or 0)
        overdue_lines = lines.filtered(
            lambda l: l.date_maturity and l.date_maturity < cutoff and l.amount_residual > 0)
        if overdue_lines:
            vals["overdue"] = sum(overdue_lines.mapped("amount_residual"))
            oldest = min(overdue_lines.mapped("date_maturity"))
            vals["overdue_days"] = (today - oldest).days

        if company.credit_include_open_orders:
            orders = self.env["sale.order"].sudo().search([
                ("partner_id", "child_of", commercial.id),
                ("company_id", "=", company.id),
                ("state", "=", "sale"),
                ("invoice_status", "!=", "invoiced"),
            ])
            vals["open_orders"] = sum(
                order.currency_id._convert(
                    order.amount_to_invoice, currency, company, today)
                for order in orders
            )
        return vals

    @api.model
    def _credit_status_from_values(self, vals, company):
        exposure = vals["receivable"] + vals["open_orders"]
        limit = vals["limit"]
        if vals["hold"]:
            return "hold"
        if company.credit_block_overdue and vals["overdue"] > 0:
            return "overdue"
        if limit > 0 and exposure > limit:
            return "exceeded"
        if limit > 0 and exposure / limit * 100.0 >= (company.credit_warning_threshold or 100.0):
            return "warning"
        return "ok"

    @api.depends_context("company")
    def _compute_credit_control(self):
        company = self.env.company
        for partner in self:
            vals = partner._credit_control_values(company)
            exposure = vals["receivable"] + vals["open_orders"]
            limit = vals["limit"]
            partner.credit_currency_id = vals["currency"]
            partner.credit_limit_effective = limit
            partner.credit_receivable = vals["receivable"]
            partner.credit_open_orders = vals["open_orders"]
            partner.credit_exposure = exposure
            partner.credit_available = (limit - exposure) if limit > 0 else 0.0
            partner.credit_usage_pct = (exposure / limit * 100.0) if limit > 0 else 0.0
            partner.credit_overdue_amount = vals["overdue"]
            partner.credit_overdue_days = vals["overdue_days"]
            partner.credit_status = self._credit_status_from_values(vals, company)

    # -------------------------------------------------------------------------
    # Checks used by sale.order
    # -------------------------------------------------------------------------
    def _get_credit_blocking_reasons(self, company=None, extra_amount=0.0):
        """Return a list of human-readable reasons why a new order of
        `extra_amount` (company currency) must not be confirmed."""
        self.ensure_one()
        company = company or self.env.company
        vals = self._credit_control_values(company)
        currency = vals["currency"]
        fmt = lambda amount: formatLang(self.env, amount, currency_obj=currency)
        reasons = []

        if vals["hold"]:
            reasons.append(_("The customer is on credit hold%(reason)s.",
                             reason=(": %s" % vals["hold_reason"]) if vals["hold_reason"] else ""))

        if company.credit_block_overdue and vals["overdue"] > 0:
            reasons.append(_(
                "The customer has %(amount)s of overdue invoices (oldest %(days)s days late).",
                amount=fmt(vals["overdue"]), days=vals["overdue_days"]))

        limit = vals["limit"]
        exposure = vals["receivable"] + vals["open_orders"]
        if limit > 0 and exposure + extra_amount > limit:
            reasons.append(_(
                "This order (%(order)s) brings the exposure to %(total)s, "
                "above the credit limit of %(limit)s (currently used: %(used)s).",
                order=fmt(extra_amount), total=fmt(exposure + extra_amount),
                limit=fmt(limit), used=fmt(exposure)))
        return reasons

    # -------------------------------------------------------------------------
    # Security: only credit managers can change the hold flag
    # -------------------------------------------------------------------------
    def _check_credit_hold_rights(self, vals):
        if {"credit_hold", "credit_hold_reason"} & set(vals) and not self.env.su \
                and not self.env.user.has_group(CREDIT_MANAGER_GROUP):
            raise AccessError(_("Only Credit Managers can change a customer's credit hold."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("credit_hold") or vals.get("credit_hold_reason"):
                self._check_credit_hold_rights(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._check_credit_hold_rights(vals)
        return super().write(vals)
