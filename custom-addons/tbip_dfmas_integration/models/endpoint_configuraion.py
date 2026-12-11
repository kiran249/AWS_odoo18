import requests
import time
import uuid

from odoo import api, fields, models, _

import logging

_logger = logging.getLogger(__name__)

class EndpointConfiguration(models.Model):
    _name = 'endpoint.configuration'
    _description = 'WSO2 Endpoint Configuration'

    name = fields.Char(required=True)

    code = fields.Selection([
        ('lenders', 'Lenders'),
        ('schedules', 'Debt Schedules'),
        ('disbursements', 'Disbursements'),
        ('payment_requests', 'Payment Requests'),
        ('deposit_confirmations', 'Deposit Confirmations'),
        ('payment_confirmations', 'Payment Confirmations'),
    ], required=True)

    direction = fields.Selection([
        ('inbound', 'Inbound'),
        ('outbound', 'Outbound'),
    ], required=True)

    endpoint_url = fields.Char(required=True)

    active = fields.Boolean(default=True)

    expected_timeout = fields.Integer(
        default=30
    )
    
    http_method = fields.Selection([
    ('GET','GET'),
    ('POST','POST')
    ])

    current_status = fields.Selection([
        ('healthy', 'Healthy'),
        ('warning', 'Warning'),
        ('critical', 'Critical')
    ], default='healthy')

    last_checked_on = fields.Datetime()

    last_response_time_ms = fields.Float()

    last_http_code = fields.Char()

    failure_count = fields.Integer(default=0)


     # ---------------------------------------------------------
    # HEALTH CHECK
    # ---------------------------------------------------------

    def perform_health_check(self):

        self.ensure_one()

        return True


    @api.model
    def run_scheduled_health_checks(self):

        endpoints = self.search([('active', '=', True)])

        for endpoint in endpoints:
            endpoint.perform_health_check()

        return True
