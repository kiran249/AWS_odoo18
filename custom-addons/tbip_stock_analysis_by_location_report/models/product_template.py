from odoo import fields, models


class ProductTemplate(models.Model):
    """Inherited product template to add additional fields and compute methods
     for quantity computation"""
    _inherit = 'product.template'

    qty_incoming = fields.Float(string='Incoming Qty',
                                compute='_compute_quantities', store=True,
                                help='Incoming quantity of the product')
    qty_outgoing = fields.Float(string='Outgoing Qty',
                                compute='_compute_quantities', store=True,
                                help='Outgoing quantity of the product')
    qty_avail = fields.Float(string='Available Qty',
                             compute='_compute_quantities', store=True,
                             help='Available quantity of the product')
    qty_virtual = fields.Float(string='Virtual Qty',
                               compute='_compute_quantities', store=True,
                               help='Virtual quantity of the product')

    def _compute_quantities(self):
        """Function for computing the incoming, outgoing,available, and virtual
         quantities for the product template"""
        res = super()._compute_quantities()
        for template in self:
            template.qty_incoming = template.incoming_qty
            template.qty_outgoing = template.outgoing_qty
            template.qty_avail = template.qty_available
            template.qty_virtual = template.virtual_available
        return res
