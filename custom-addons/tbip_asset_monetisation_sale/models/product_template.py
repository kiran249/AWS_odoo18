from odoo import models, fields, _


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    rented_asset_count = fields.Integer(
        compute='_compute_rented_asset_count',
        string='Rented Assets')

    def _compute_rented_asset_count(self):
        for tmpl in self:
            products = tmpl.product_variant_ids
            count = 0
            if products:
                count = self.env['sale.order.line'].search_count([
                    ('product_id', 'in', products.ids),
                    ('order_id.is_monetisation', '=', True),
                    ('order_id.monetisation_type', '=', 'rental'),
                    ('order_id.state', '=', 'sale'),
                    ('asset_id.encumbrance', '=', 'rented'),
                ])
            tmpl.rented_asset_count = count

    def action_view_rented_assets(self):
        self.ensure_one()
        products = self.product_variant_ids
        lines = self.env['sale.order.line'].search([
            ('product_id', 'in', products.ids),
            ('order_id.is_monetisation', '=', True),
            ('order_id.monetisation_type', '=', 'rental'),
            ('order_id.state', '=', 'sale'),
            ('asset_id.encumbrance', '=', 'rented'),
        ])
        asset_ids = lines.mapped('asset_id').ids
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rented Assets'),
            'res_model': 'asset.asset',
            'view_mode': 'list,form',
            'domain': [('id', 'in', asset_ids)],
        }


class ProductProduct(models.Model):
    _inherit = 'product.product'

    rented_asset_count = fields.Integer(
        related='product_tmpl_id.rented_asset_count',
        string='Rented Assets')

    def action_view_rented_assets(self):
        self.ensure_one()
        return self.product_tmpl_id.action_view_rented_assets()
