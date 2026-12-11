from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.tools import config, float_compare


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    @api.constrains('product_id', 'quantity')
    def check_negative_qty(self):
        # Allow callers to skip the check via context key.
        # e.g. subcontracting receipts pass skip_negative_qty_check=True.
        if self.env.context.get('skip_negative_qty_check'):
            return

        p = self.env['decimal.precision'].precision_get('Product Unit of Measure')

        # During test runs the check is opt-in via context to avoid
        # breaking unrelated tests.  In production it always runs.
        check_negative_qty = (
            config['test_enable'] and self.env.context.get('test_stock_no_negative')
        ) or not config['test_enable']

        if not check_negative_qty:
            return

        for quant in self:
            disallowed_by_product = (
                not quant.product_id.allow_negative_stock
                and not quant.product_id.categ_id.allow_negative_stock
            )
            disallowed_by_location = not quant.location_id.allow_negative_stock

            if (
                float_compare(quant.quantity, 0, precision_digits=p) == -1
                and quant.product_id.is_storable
                and quant.location_id.usage in ['internal', 'transit']
                and disallowed_by_product
                and disallowed_by_location
            ):
                lot_info = ''
                if quant.lot_id:
                    lot_info = _(' lot %(name)s', name=quant.lot_id.display_name)
                raise ValidationError(
                    _(
                        "You cannot validate this stock operation because the "
                        "stock level of the product '%(name)s'%(lot_info)s would "
                        "become negative (%(quantity)s) on the stock location "
                        "'%(location)s' and negative stock is not allowed for "
                        "this product and/or location."
                    ) % {
                        'name': quant.product_id.display_name,
                        'lot_info': lot_info,
                        'quantity': quant.quantity,
                        'location': quant.location_id.complete_name,
                    }
                )
