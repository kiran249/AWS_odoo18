
from odoo import api, fields, models, _
from datetime import timedelta

class AuditLogEntry(models.Model):
    _name = 'audit.log.entry'
    _description = 'Audit Log ENtry'
    _order = 'timestamp desc'
    _rec_name = 'name'

    name = fields.Char(
        string="Name",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: _("New"),
    )
    timestamp = fields.Datetime(required=True,default=fields.Datetime.now)
    trace_id = fields.Char(string='Correlation ID',index=True)
    api_endpoint = fields.Char(required=True,string="API Endpoint")
    http_method = fields.Selection([
        ('get', 'GET'),
        ('post', 'POST'),
        ('put', 'PUT'),
        ('delete', 'DELETE'),
    ],string="Method")
    source_module = fields.Selection([
        ('lender', 'Lender Master'),
        ('schedule', 'Debt Schedule'),
        ('disbursement', 'Disbursement'),
        ('payment_request', 'Payment Request'),
        ('payment_confirmation', 'Payment Confirmation'),
        ('deposit_confirmation', 'Deposit Confirmation'),
        ('manual_upload', 'Manual Upload'),
    ])
    status_code = fields.Integer()

    response_time_ms = fields.Integer()

    state = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed'),
    ])
    token_used = fields.Char()
    request_ip = fields.Char(string="Requested IP")
    request_payload = fields.Text()
    response_payload = fields.Text()
    error_message = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "audit.log.entry"
                ) or _("New")

        return super().create(vals_list)


    @api.model
    def cron_cleanup_audit_logs(self):

        config = self.env["ir.config_parameter"].sudo()

        cleanup_date = config.get_param("tbip_dmfas_integration.audit_log_cleanup_date")

        retention_days = int(config.get_param("tbip_dmfas_integration.audit_log_retention_days",default="0",))

        cutoffs = []

        if cleanup_date:
            cutoffs.append(fields.Datetime.to_datetime(cleanup_date))

        if retention_days > 0:
            cutoffs.append(fields.Datetime.now() - timedelta(days=retention_days))

        if not cutoffs:
            return

        # Use the latest cutoff
        cutoff = max(cutoffs)

        BATCH_SIZE = 5000

        while True:

            logs = self.search([("create_date", "<", cutoff)],order="id",limit=BATCH_SIZE,)

            if not logs:
                break

            logs.unlink()

            self.env.cr.commit()