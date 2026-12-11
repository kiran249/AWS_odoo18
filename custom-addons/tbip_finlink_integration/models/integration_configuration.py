from odoo import fields, models


class IntegrationConfiguration(models.Model):
    
    _inherit = "integration.configuration"

    batch_transaction_path = fields.Char(
        string="Batch Transaction Path",
        default="/transaction",
        help="Full endpoint = base_url + this path.",)
    
    single_transaction_path = fields.Char(
        string="Sinlgle Transaction Path",
        default="/transaction",
        help="Full endpoint = base_url + this path.",)
    
    smartcash_transaction_path = fields.Char(
        string="SmartCash Transaction Path",
        default="/smartcash",
        help="Full endpoint = base_url + this path.",
    )
   