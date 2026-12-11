from odoo import fields, models


class ProductProduct(models.Model):
    """Inherited product template to add additional fields and compute methods
    for quantity computation"""
    _inherit = 'product.product'

    qty_incoming = fields.Float(string='Incoming Qty',
                                compute='_compute_quantities', store=True,
                                help='Incoming Product Quantity')
    qty_outgoing = fields.Float(string='Outgoing Qty',
                                compute='_compute_quantities', store=True,
                                help='Outgoing Product Quantity')
    qty_avail = fields.Float(string='Available Qty',
                             compute='_compute_quantities', store=True,
                             help='Available Quantity')
    qty_virtual = fields.Float(string='Virtual Qty',help='Virtual Quantity',
                               compute='_compute_quantities', store=True)

    def _compute_quantities_dict(self, lot_id, owner_id, package_id,
                                 from_date=False, to_date=False):
        """Function for computing the incoming, outgoing,available, and virtual
                 quantities for the product"""
        res = super()._compute_quantities_dict(lot_id, owner_id, package_id,
                                               from_date=False, to_date=False)
        for product in self.with_context(prefetch_fields=False):
            product_id = product.id
            product.qty_incoming = res[product_id]['incoming_qty']
            product.qty_outgoing = res[product_id]['outgoing_qty']
            product.qty_avail = res[product_id]['qty_available']
            product.qty_virtual = res[product_id]['virtual_available']
        return res
