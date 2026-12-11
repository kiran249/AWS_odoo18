from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cash_product_tmpl_id = fields.Many2one(
        'product.template',
        string='Default Cash Item',
        domain="[('product_variant_ids', '!=', False)]",
        config_parameter='tbip_cash_denomination.cash_product_tmpl_id')
    treasury_location_id = fields.Many2one(
        'stock.location',
        string='Treasury Location',
        domain="[('usage', '=', 'internal')]",
        config_parameter='tbip_cash_denomination.treasury_location_id')
    counterpart_location_id = fields.Many2one(
        'stock.location',
        string='Cash Counterpart Location',
        help='Virtual location used as the source for inbound and the '
             'destination for outbound cash moves.',
        config_parameter='tbip_cash_denomination.counterpart_location_id')
    receipt_picking_type_id = fields.Many2one(
        'stock.picking.type',
        string='Cash Receipt Operation Type',
        help='Operation type used for inbound (receive) cash transfers.',
        config_parameter='tbip_cash_denomination.receipt_picking_type_id')
    payment_picking_type_id = fields.Many2one(
        'stock.picking.type',
        string='Cash Payment Operation Type',
        help='Operation type used for outbound (send) cash transfers.',
        config_parameter='tbip_cash_denomination.payment_picking_type_id')
