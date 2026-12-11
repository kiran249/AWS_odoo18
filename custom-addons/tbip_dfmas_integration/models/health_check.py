from odoo import api, fields, models, _



class HealthCheck(models.Model):
    _name = 'health.check'
    _description = 'Health Check'

    endpoint_id = fields.Many2one('endpoint.configuration')

    check_time = fields.Datetime()

    http_code = fields.Char()

    response_time_ms = fields.Float()

    status = fields.Selection([
        ('healthy','Healthy'),
        ('warning','Warning'),
        ('critical','Critical')
    ])

    message = fields.Text()

    correlation_id = fields.Char()