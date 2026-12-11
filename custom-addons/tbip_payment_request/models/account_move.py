from odoo import models, fields, api

class AccountMove(models.Model):
    _inherit = 'account.move'

    sequence = fields.Integer(default=10)
    
    bill_type_priority = fields.Integer(
        related='bill_type_id.priority',
        string='Bill Type Priority',
        store=True,
    )