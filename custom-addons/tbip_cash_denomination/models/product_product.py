from odoo import api, fields, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    cash_denomination_id = fields.Many2one(
        'cash.currency.denomination', string='Cash Denomination',
        readonly=True, copy=False, index=True)
    cash_currency_id = fields.Many2one(
        related='cash_denomination_id.currency_id', string='Cash Currency',
        store=True)
    denomination_value = fields.Float(
        string='Denomination Value',
        compute='_compute_denomination_value',
        store=True,
        digits='Product Price',
        help='Face value of this denomination: from the Currency '
             'Denomination Master, else from the denomination attribute '
             'value of the variant.',
    )

    @api.depends(
        'cash_denomination_id.value',
        'product_template_attribute_value_ids.denomination_value',
    )
    def _compute_denomination_value(self):
        for product in self:
            if product.cash_denomination_id:
                product.denomination_value = product.cash_denomination_id.value
                continue
            values = product.product_template_attribute_value_ids.filtered(
                lambda v: v.denomination_value)
            product.denomination_value = \
                values[0].denomination_value if values else 0.0

    def _get_on_hand_qty(self, location):
        """Physical notes on hand for this variant at ``location``."""
        self.ensure_one()
        if not location:
            return 0.0
        return self.with_context(location=location.id).qty_available