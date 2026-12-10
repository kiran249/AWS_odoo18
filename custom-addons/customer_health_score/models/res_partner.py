import bisect
import logging
import math
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.tools import format_date, formatLang

from .res_config_settings import ALERT_PARAM, WEIGHT_PARAMS

_logger = logging.getLogger(__name__)

HEALTH_SEGMENTS = [
    ("champion", "Champion"),
    ("loyal", "Loyal"),
    ("promising", "Promising"),
    ("new", "New"),
    ("needs_attention", "Needs Attention"),
    ("at_risk", "At Risk"),
    ("hibernating", "Hibernating"),
    ("lost", "Lost"),
]
GOOD_SEGMENTS = {"champion", "loyal"}
BAD_SEGMENTS = {"at_risk", "hibernating", "lost"}
NEW_CUSTOMER_DAYS = 90
ALERT_SUMMARY = "Customer health dropped"


def _band(value, thresholds):
    """Return 5..1: 5 if value <= thresholds[0], 4 if <= thresholds[1], ..."""
    for i, limit in enumerate(thresholds):
        if value <= limit:
            return 5 - i
    return 1


class ResPartner(models.Model):
    _inherit = "res.partner"

    health_score = fields.Integer(
        string="Health Score", readonly=True, aggregator="avg",
        help="0 (worst) to 100 (best), recomputed every night from recency, "
             "frequency and amount of purchases and payment punctuality.")
    health_segment = fields.Selection(
        HEALTH_SEGMENTS, string="Health Segment", readonly=True, index=True,
        group_expand=True)
    health_recency_score = fields.Integer(string="Recency (1-5)", readonly=True)
    health_frequency_score = fields.Integer(string="Frequency (1-5)", readonly=True)
    health_monetary_score = fields.Integer(string="Monetary (1-5)", readonly=True)
    health_payment_score = fields.Integer(string="Payment (1-5)", readonly=True)
    health_currency_id = fields.Many2one("res.currency", readonly=True)
    health_last_order_date = fields.Date(string="Last Order", readonly=True)
    health_recency_days = fields.Integer(string="Days Since Last Order", readonly=True)
    health_order_count = fields.Integer(
        string="Orders (12 months)", readonly=True, aggregator="sum")
    health_revenue = fields.Monetary(
        string="Revenue (12 months)", currency_field="health_currency_id",
        readonly=True, aggregator="sum")
    health_revenue_previous = fields.Monetary(
        string="Revenue (previous 12 months)", currency_field="health_currency_id",
        readonly=True, aggregator="sum")
    health_trend_pct = fields.Float(
        string="Revenue Trend (%)", readonly=True, aggregator="avg",
        help="Revenue of the last 12 months compared with the 12 months before.")
    health_payment_delay = fields.Float(
        string="Average Payment Delay (days)", readonly=True, digits=(16, 1),
        aggregator="avg",
        help="Average number of days invoices due in the last 12 months were "
             "paid after their due date (still unpaid ones count until today).")
    health_computed_on = fields.Datetime(string="Health Computed On", readonly=True)
    health_snapshot_ids = fields.One2many(
        "customer.health.snapshot", "partner_id", string="Health History")
    health_snapshot_count = fields.Integer(compute="_compute_health_snapshot_count")

    def _compute_health_snapshot_count(self):
        data = dict(self.env["customer.health.snapshot"]._read_group(
            [("partner_id", "in", self.ids)], ["partner_id"], ["__count"]))
        for partner in self:
            partner.health_snapshot_count = data.get(partner, 0)

    # -------------------------------------------------------------------------
    # Data collection
    # -------------------------------------------------------------------------
    @api.model
    def _health_collect_sales(self, company, today):
        """Per commercial partner: first/last order date (all time), order
        count and revenue (company currency, untaxed) for the last 12 months
        and the 12 months before."""
        currency = company.currency_id
        start_12 = today - relativedelta(months=12)
        start_24 = today - relativedelta(months=24)
        SaleOrder = self.env["sale.order"].sudo()
        domain = [("state", "=", "sale"), ("company_id", "=", company.id)]

        stats = defaultdict(lambda: {
            "first": None, "last": None, "count": 0,
            "revenue": 0.0, "revenue_previous": 0.0,
        })
        for partner, first, last in SaleOrder._read_group(
                domain, ["partner_id"], ["date_order:min", "date_order:max"]):
            entry = stats[partner.commercial_partner_id.id]
            first, last = first.date(), last.date()
            entry["first"] = min(entry["first"] or first, first)
            entry["last"] = max(entry["last"] or last, last)

        orders = SaleOrder.search_fetch(
            domain + [("date_order", ">=", fields.Datetime.to_datetime(start_24))],
            ["partner_id", "date_order", "amount_untaxed", "currency_id"])
        for order in orders:
            order_date = order.date_order.date()
            amount = order.currency_id._convert(
                order.amount_untaxed, currency, company, order_date)
            entry = stats[order.partner_id.commercial_partner_id.id]
            if order_date >= start_12:
                entry["count"] += 1
                entry["revenue"] += amount
            else:
                entry["revenue_previous"] += amount
        return stats

    @api.model
    def _health_collect_payment_delays(self, company, today, partner_ids):
        """Average days late per commercial partner, for customer invoices
        due in the last 12 months. Unpaid invoices count as late until today."""
        start_12 = today - relativedelta(months=12)
        invoices = self.env["account.move"].sudo().search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("company_id", "=", company.id),
            ("commercial_partner_id", "in", list(partner_ids)),
            ("invoice_date_due", ">=", start_12),
            ("invoice_date_due", "<=", today),
            ("payment_state", "!=", "reversed"),
        ])
        delays = defaultdict(list)
        for invoice in invoices:
            due = invoice.invoice_date_due
            if invoice.payment_state in ("paid", "in_payment"):
                receivable = invoice.line_ids.filtered(
                    lambda line: line.account_id.account_type == "asset_receivable")
                pay_dates = receivable.matched_credit_ids.mapped("max_date")
                paid_on = max(pay_dates) if pay_dates else due
            else:
                paid_on = today
            delays[invoice.commercial_partner_id.id].append(max(0, (paid_on - due).days))
        return {pid: sum(days) / len(days) for pid, days in delays.items()}

    # -------------------------------------------------------------------------
    # Scoring
    # -------------------------------------------------------------------------
    @api.model
    def _health_weights(self):
        params = self.env["ir.config_parameter"].sudo()
        weights = {}
        for key, (param, default) in WEIGHT_PARAMS.items():
            try:
                weights[key] = max(0, int(params.get_param(param, default)))
            except (TypeError, ValueError):
                weights[key] = default
        if not sum(weights.values()):
            weights = {key: default for key, (_param, default) in WEIGHT_PARAMS.items()}
        return weights

    @api.model
    def _health_segment(self, recency, frequency, entry, today):
        if (entry["first"] and (today - entry["first"]).days <= NEW_CUSTOMER_DAYS
                and entry["count"] <= 1):
            return "new"
        if recency >= 4 and frequency >= 4:
            return "champion"
        if recency >= 3 and frequency >= 3:
            return "loyal"
        if recency >= 4:
            return "promising"
        if recency == 3:
            return "needs_attention"
        if recency == 2:
            return "at_risk" if frequency >= 2 else "hibernating"
        return "lost"

    @api.model
    def _health_compute_values(self, company=None, today=None):
        """Return {commercial partner id: values to write} for every customer
        with at least one confirmed sales order."""
        company = company or self.env.company
        today = today or fields.Date.context_today(self)
        stats = self._health_collect_sales(company, today)
        delays = self._health_collect_payment_delays(company, today, stats.keys())
        weights = self._health_weights()
        total_weight = sum(weights.values())

        revenues = sorted(e["revenue"] for e in stats.values() if e["revenue"] > 0)
        now = fields.Datetime.now()
        result = {}
        for partner_id, entry in stats.items():
            recency_days = (today - entry["last"]).days
            recency = _band(recency_days, (30, 90, 180, 365))
            frequency = next((5 - i for i, minimum in enumerate((12, 6, 3, 2))
                              if entry["count"] >= minimum), 1)
            if entry["revenue"] > 0:
                rank = bisect.bisect_right(revenues, entry["revenue"])
                monetary = max(1, min(5, math.ceil(rank / len(revenues) * 5)))
            else:
                monetary = 1
            delay = delays.get(partner_id)
            payment = _band(delay, (0.5, 7, 15, 30)) if delay is not None else 3

            subscores = {"recency": recency, "frequency": frequency,
                         "monetary": monetary, "payment": payment}
            score = round(sum(weights[k] * (s - 1) / 4 for k, s in subscores.items())
                          / total_weight * 100)
            previous = entry["revenue_previous"]
            trend = ((entry["revenue"] - previous) / previous * 100.0) if previous else 0.0

            result[partner_id] = {
                "health_score": score,
                "health_segment": self._health_segment(recency, frequency, entry, today),
                "health_recency_score": recency,
                "health_frequency_score": frequency,
                "health_monetary_score": monetary,
                "health_payment_score": payment,
                "health_currency_id": company.currency_id.id,
                "health_last_order_date": entry["last"],
                "health_recency_days": recency_days,
                "health_order_count": entry["count"],
                "health_revenue": entry["revenue"],
                "health_revenue_previous": previous,
                "health_trend_pct": trend,
                "health_payment_delay": delay or 0.0,
                "health_computed_on": now,
            }
        return result

    # -------------------------------------------------------------------------
    # Cron / actions
    # -------------------------------------------------------------------------
    @api.model
    def _cron_compute_health_score(self):
        company = self.env.company
        today = fields.Date.context_today(self)
        values = self._health_compute_values(company, today)
        Partner = self.sudo().with_context(tracking_disable=True)
        alert = str(self.env["ir.config_parameter"].sudo().get_param(
            ALERT_PARAM, "False")).lower() in ("1", "true", "yes")

        partners = Partner.browse(list(values))
        dropped = Partner
        for partner in partners:
            vals = values[partner.id]
            if partner.health_segment in GOOD_SEGMENTS and vals["health_segment"] in BAD_SEGMENTS:
                dropped |= partner
            partner.write(vals)

        # Customers that no longer have any confirmed order.
        Partner.search([("health_segment", "!=", False), ("id", "not in", partners.ids)]).write({
            "health_segment": False, "health_score": 0, "health_computed_on": fields.Datetime.now(),
        })

        self.env["customer.health.snapshot"].sudo()._record(partners, today)
        if alert:
            for partner in dropped:
                partner._health_notify_drop()
        _logger.info("Customer health computed for %s customers (%s dropped).",
                     len(partners), len(dropped))
        return True

    def _health_notify_drop(self):
        self.ensure_one()
        segments = dict(self._fields["health_segment"]._description_selection(self.env))
        currency = self.health_currency_id or self.env.company.currency_id
        body = _(
            "Customer health dropped to %(segment)s (score %(score)s). "
            "Last order: %(last)s (%(days)s days ago), %(count)s orders and "
            "%(revenue)s in the last 12 months (trend %(trend)s%%).",
            segment=segments.get(self.health_segment),
            score=self.health_score,
            last=format_date(self.env, self.health_last_order_date),
            days=self.health_recency_days,
            count=self.health_order_count,
            revenue=formatLang(self.env, self.health_revenue, currency_obj=currency),
            trend=round(self.health_trend_pct),
        )
        self.message_post(body=body)
        user = self.user_id
        if user and user.active and not user.share:
            already = self.activity_ids.filtered(
                lambda a: a.summary == ALERT_SUMMARY and a.user_id == user)
            if not already:
                self.activity_schedule(
                    "mail.mail_activity_data_todo",
                    date_deadline=fields.Date.context_today(self) + timedelta(days=3),
                    summary=ALERT_SUMMARY,
                    note=body,
                    user_id=user.id,
                )

    def action_compute_health_score(self):
        self.env["res.partner"]._cron_compute_health_score()
        return True

    def action_view_health_history(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "customer_health_score.action_customer_health_snapshot")
        action["domain"] = [("partner_id", "=", self.commercial_partner_id.id)]
        action["context"] = {"search_default_group_by_date": 0}
        action["name"] = _("Health History: %s", self.commercial_partner_id.display_name)
        return action
