from odoo import api, fields, models
from odoo.exceptions import UserError


class CashCurrencyDenomination(models.Model):
    """Currency Denomination Master: the notes of a currency held in
    treasuries. Each denomination is backed by a stock product so balances,
    transfers and stock checks keep working; users never handle the
    product directly."""
    _name = 'cash.currency.denomination'
    _description = 'Cash Currency Denomination'
    _order = 'currency_id, value desc'

    name = fields.Char(compute='_compute_name', store=True)
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True, index=True,
        ondelete='restrict')
    value = fields.Float(
        string='Face Value', required=True, digits='Product Price')
    active = fields.Boolean(default=True)
    product_id = fields.Many2one(
        'product.product', string='Stock Product', copy=False,
        ondelete='restrict', index=True,
        help='Stock product holding this denomination. Created '
             'automatically when left empty; an existing cash product can '
             'be linked instead (e.g. a Cash LAK variant).')

    _sql_constraints = [
        ('currency_value_uniq', 'unique(currency_id, value)',
         'This denomination already exists for the currency.'),
        ('product_uniq', 'unique(product_id)',
         'This product is already linked to another denomination.'),
        ('value_positive', 'CHECK(value > 0)',
         'The face value must be greater than zero.'),
    ]

    @api.depends('value', 'currency_id.name')
    def _compute_name(self):
        for rec in self:
            value = int(rec.value) if rec.value == int(rec.value) else rec.value
            rec.name = '%s %s' % ('{:,}'.format(value), rec.currency_id.name or '')

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.product_id:
                rec.product_id.cash_denomination_id = rec
            else:
                rec.product_id = rec._create_cash_product()
        return records

    def write(self, vals):
        if {'value', 'currency_id', 'product_id'} & set(vals):
            used = self.filtered(lambda d: d.product_id and self.env[
                'stock.move'].search_count([('product_id', '=', d.product_id.id)]))
            if used:
                raise UserError(self.env._(
                    'Denomination %s already has cash movements and cannot be '
                    'changed. Archive it and create a new one instead.',
                    ', '.join(used.mapped('name'))))
        res = super().write(vals)
        if {'value', 'currency_id'} & set(vals):
            for rec in self.filtered('product_id'):
                rec.product_id.product_tmpl_id.name = 'Cash %s' % rec.name
        return res

    def _create_cash_product(self):
        self.ensure_one()
        category = self.env.ref(
            'tbip_cash_denomination.product_category_cash',
            raise_if_not_found=False)
        template = self.env['product.template'].sudo().create({
            'name': 'Cash %s' % self.name,
            'type': 'consu',
            'is_storable': True,
            'categ_id': category.id if category else False,
            'sale_ok': False,
            'purchase_ok': False,
            'list_price': 0.0,
            'standard_price': 0.0,
        })
        product = template.product_variant_id
        product.cash_denomination_id = self
        return product


class ResCurrency(models.Model):
    _inherit = 'res.currency'

    cash_denomination_ids = fields.One2many(
        'cash.currency.denomination', 'currency_id',
        string='Cash Denominations')