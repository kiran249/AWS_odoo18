
from odoo import api, fields, models, _


class AuditLogEntry(models.Model):
    _name = 'audit.log.entry'
    _description = 'Audit Log ENtry'
    _order = 'timestamp desc'

    timestamp = fields.Datetime(required=True,default=fields.Datetime.now)
    trace_id = fields.Char(string='Correlation ID',index=True)
    api_endpoint = fields.Char(required=True)
    http_method = fields.Selection([
        ('get', 'GET'),
        ('post', 'POST'),
        ('put', 'PUT'),
        ('delete', 'DELETE'),
    ])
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
    request_ip = fields.Char()
    request_payload = fields.Text()
    response_payload = fields.Text()
    error_message = fields.Text()