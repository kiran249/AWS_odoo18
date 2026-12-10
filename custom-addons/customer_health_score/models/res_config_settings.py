from odoo import _, fields, models
from odoo.exceptions import ValidationError

# ir.config_parameter keys and defaults for the score weights (percent).
WEIGHT_PARAMS = {
    "recency": ("customer_health_score.weight_recency", 30),
    "frequency": ("customer_health_score.weight_frequency", 25),
    "monetary": ("customer_health_score.weight_monetary", 25),
    "payment": ("customer_health_score.weight_payment", 20),
}
ALERT_PARAM = "customer_health_score.alert_on_drop"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    health_weight_recency = fields.Integer(
        string="Recency Weight", default=30,
        config_parameter=WEIGHT_PARAMS["recency"][0])
    health_weight_frequency = fields.Integer(
        string="Frequency Weight", default=25,
        config_parameter=WEIGHT_PARAMS["frequency"][0])
    health_weight_monetary = fields.Integer(
        string="Monetary Weight", default=25,
        config_parameter=WEIGHT_PARAMS["monetary"][0])
    health_weight_payment = fields.Integer(
        string="Payment Weight", default=20,
        config_parameter=WEIGHT_PARAMS["payment"][0])
    health_alert_on_drop = fields.Boolean(
        string="Alert Salespeople on Drop",
        config_parameter=ALERT_PARAM,
        help="Create a to-do activity for the salesperson when a Champion or "
             "Loyal customer becomes At Risk, Hibernating or Lost.")

    def set_values(self):
        for settings in self:
            weights = (settings.health_weight_recency, settings.health_weight_frequency,
                       settings.health_weight_monetary, settings.health_weight_payment)
            if any(w < 0 for w in weights) or not sum(weights):
                raise ValidationError(_(
                    "Customer health weights must be zero or positive, and not all zero."))
        return super().set_values()

    def action_compute_customer_health(self):
        self.env["res.partner"]._cron_compute_health_score()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("Customer health scores updated."),
            },
        }
