from odoo import api, fields, models, _
from datetime import timedelta


class AuditLog(models.Model):
    _name = "audit.log"
    _description = "Integration API Audit Log"
    _order = "timestamp desc"
    _rec_name = "name"

    name = fields.Char(string="Reference",required=True,readonly=True,copy=False,default=lambda self: _("New"),)

    # =========================================================
    # INTEGRATION
    # =========================================================

    integration = fields.Selection(
        [
            ("dmfas", "DMFAS"),
            ("finlink", "FinLink"),
            ("taxris", "TaxRIS"),
            ("asycuda", "Asycuda"),
            ("smartcash", "SmartCash"),
            ("other", "Other"),
        ],string="Integration",required=True,index=True,)

    direction = fields.Selection(
        [
            ("inbound", "Inbound"),
            ("outbound", "Outbound"),
        ],string="Direction",required=True,index=True,)

    api_name = fields.Char(string="API Name",required=True,index=True,)

    # =========================================================
    # API INFORMATION
    # =========================================================

    api_endpoint = fields.Char(string="API Endpoint",required=True,)

    http_method = fields.Selection(
        [
            ("get", "GET"),
            ("post", "POST"),
            ("put", "PUT"),
            ("patch", "PATCH"),
            ("delete", "DELETE"),
        ],string="HTTP Method",required=True,)

    # =========================================================
    # TRACE INFORMATION
    # =========================================================

    trace_id = fields.Char(string="Correlation ID",index=True,)

    idempotency_key = fields.Char(string="Idempotency Key",index=True,)

    # =========================================================
    # REQUEST
    # =========================================================

    request_headers = fields.Text(string="Request Headers",)

    request_payload = fields.Text(string="Request Payload",)

    request_ip = fields.Char(string="Requested IP",)

    # =========================================================
    # RESPONSE
    # =========================================================

    status_code = fields.Integer(string="HTTP Status Code",)

    response_headers = fields.Text(string="Response Headers",)

    response_payload = fields.Text(string="Response Payload",)

    response_time_ms = fields.Integer(string="Response Time (ms)",)

    # =========================================================
    # RESULT
    # =========================================================

    state = fields.Selection(
        [
            ("success", "Success"),
            ("failed", "Failed"),
        ],string="Status",index=True,)

    error_message = fields.Text(string="Error Message",)

    # =========================================================
    # SECURITY
    # =========================================================

    token_present = fields.Boolean(string="Authentication Token Present",)

    # =========================================================
    # RELATED BUSINESS RECORD
    # =========================================================

    model_name = fields.Char(string="Related Model",)

    record_id = fields.Integer(string="Related Record ID",)

    record_reference = fields.Char(string="Related Record Reference",)

    # =========================================================
    # TIMING
    # =========================================================

    timestamp = fields.Datetime(string="Started At",required=True,default=fields.Datetime.now,index=True,)

    completed_at = fields.Datetime(string="Completed At",)

    # =========================================================
    # CREATE
    # =========================================================

    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (self.env["ir.sequence"].next_by_code("audit.log") or _("New"))

        return super().create(vals_list)

    # =========================================================
    # CLEANUP
    # =========================================================

    @api.model
    def cron_cleanup_audit_logs(self):

        config = self.env["ir.config_parameter"].sudo()

        cleanup_date = config.get_param("tbip_integration.audit_log_cleanup_date")

        retention_days = int(config.get_param("tbip_integration.audit_log_retention_days",default="0",))

        cutoffs = []

        if cleanup_date:
            cutoffs.append(fields.Datetime.to_datetime(cleanup_date))

        if retention_days > 0:
            cutoffs.append(fields.Datetime.now() - timedelta(days=retention_days))

        if not cutoffs:
            return

        cutoff = max(cutoffs)
        batch_size = 5000
        while True:
            logs = self.search([("create_date", "<", cutoff)],order="id",limit=batch_size,)

            if not logs:
                break

            logs.unlink()
            self.env.cr.commit()