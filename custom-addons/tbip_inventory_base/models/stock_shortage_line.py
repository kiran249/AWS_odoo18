# -*- coding: utf-8 -*-
from odoo import fields, models


class StockShortageLine(models.Model):
    _name = 'stock.shortage.line'
    _description = 'No Backorder Tracking Log'
    _order = 'date desc'
    _rec_name ="picking_id"

    picking_id = fields.Many2one(
        'stock.picking', string='Picking', required=True, index=True, ondelete='cascade')
    move_id = fields.Many2one(
        'stock.move', string='Stock Move', ondelete='set null')
    move_line_ids = fields.One2many(
        'stock.move.line', related='move_id.move_line_ids', string='Stock Move Lines')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    location_id = fields.Many2one('stock.location', string='Source Location')
    location_dest_id = fields.Many2one('stock.location', string='Destination')
    demand_qty = fields.Float(string='Demand')
    received_qty = fields.Float(string='Received')
    shortage_qty = fields.Float(string='Shortage')
    product_uom_id = fields.Many2one('uom.uom', string='UoM')
    date = fields.Datetime(string='Date', default=fields.Datetime.now)