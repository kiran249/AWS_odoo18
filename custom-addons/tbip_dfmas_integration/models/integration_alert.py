
from odoo import api, fields, models, _


class IntegrationAlert(models.Model):
    _name = 'integration.alert'
    _description = 'Integration Alert'

    name = fields.Char()

    severity = fields.Selection([
        ('info','Informational'),
        ('warning','Warning'),
        ('critical','Critical')
    ])

    endpoint_id = fields.Many2one(
        'endpoint.configuration'
    )

    generated_on = fields.Datetime()

    acknowledged = fields.Boolean()

    acknowledged_by = fields.Many2one(
        'res.users'
    )

    acknowledged_on = fields.Datetime()

    state = fields.Selection([
        ('open','Open'),
        ('acknowledged','Acknowledged'),
        ('closed','Closed')
    ])



    def action_acknowledge(self):

        self.write({
            'acknowledged': True,
            'acknowledged_by': self.env.user.id,
            'acknowledged_on': fields.Datetime.now(),
            'state': 'acknowledged',
        })