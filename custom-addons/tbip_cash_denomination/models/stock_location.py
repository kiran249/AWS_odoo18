from odoo import models, fields, api, _


class StockLocation(models.Model):
    _inherit = "stock.location"

    is_cash_treasury = fields.Boolean(string='Cash Treasury',default=False)