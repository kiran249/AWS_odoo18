from odoo import fields, models, _


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"


    audit_log_retention_days = fields.Integer(
        string="Audit Log Retention (Days)",
        config_parameter="tbip_dmfas_integration.audit_log_retention_days",
        default=90,
    )

    audit_log_cleanup_date = fields.Datetime(
        string="Audit Log Cleanup Before",
        config_parameter="tbip_dmfas_integration.audit_log_cleanup_date",
    )

    finance_advisor_user_id = fields.Many2one('res.users',string="Finance Advisor",config_parameter="tbip_dmfas_integration.finance_advisor_user_id",)
