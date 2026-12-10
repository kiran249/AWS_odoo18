from odoo import api, fields, models

from .res_partner import HEALTH_SEGMENTS


class CustomerHealthSnapshot(models.Model):
    _name = "customer.health.snapshot"
    _description = "Customer Health Snapshot"
    _order = "date desc, score desc"
    _rec_name = "partner_id"

    partner_id = fields.Many2one(
        "res.partner", string="Customer", required=True, index=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", string="Salesperson")
    date = fields.Date(required=True, index=True)
    score = fields.Integer(aggregator="avg")
    segment = fields.Selection(HEALTH_SEGMENTS)
    order_count = fields.Integer(string="Orders (12 months)", aggregator="sum")
    revenue = fields.Monetary(
        string="Revenue (12 months)", currency_field="currency_id", aggregator="sum")
    currency_id = fields.Many2one("res.currency")
    payment_delay = fields.Float(
        string="Average Payment Delay (days)", digits=(16, 1), aggregator="avg")

    _sql_constraints = [
        ("partner_date_unique", "unique(partner_id, date)",
         "Only one health snapshot per customer and day."),
    ]

    @api.model
    def _record(self, partners, date):
        """Store today's health of `partners`, replacing an earlier run of the same day."""
        self.search([("partner_id", "in", partners.ids), ("date", "=", date)]).unlink()
        return self.create([{
            "partner_id": partner.id,
            "user_id": partner.user_id.id,
            "date": date,
            "score": partner.health_score,
            "segment": partner.health_segment,
            "order_count": partner.health_order_count,
            "revenue": partner.health_revenue,
            "currency_id": partner.health_currency_id.id,
            "payment_delay": partner.health_payment_delay,
        } for partner in partners])
