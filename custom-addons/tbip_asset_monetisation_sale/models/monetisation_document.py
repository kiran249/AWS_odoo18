from odoo import models, fields


class AssetMonetisationDocument(models.Model):
    _name = 'asset.monetisation.document'
    _description = 'Asset Monetisation Authorization Document'
    _order = 'sequence, id'

    order_id = fields.Many2one(
        'sale.order', string='Monetisation Order', required=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Document Name', required=True)
    description = fields.Char(string='Description')
    file = fields.Binary(string='File', attachment=True)
    file_name = fields.Char(string='File Name')
    expiry_date = fields.Date(string='Expiry Date')
