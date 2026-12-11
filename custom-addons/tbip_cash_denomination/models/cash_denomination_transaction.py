from odoo import api, fields, models


class CashDenominationTransaction(models.Model):
    _name = 'cash.denomination.transaction'
    _description = 'Cash Denomination Transaction'
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: self.env._('New'),
    )
    payment_id = fields.Many2one(
        'account.payment',
        string='Payment',
        ondelete='set null',
        index=True,
    )
    move_type = fields.Selection(
        [('inbound', 'Receipt (Inbound)'),
         ('outbound', 'Payment (Outbound)')],
        string='Type',
        required=True,
        index=True,
    )
    partner_id = fields.Many2one('res.partner', string='Partner')
    product_tmpl_id = fields.Many2one(
        'product.template', string='Cash Item')
    location_id = fields.Many2one(
        'stock.location', string='Treasury Location', required=True)
    picking_id = fields.Many2one(
        'stock.picking', string='Cash Transfer', ondelete='set null',
        index=True)
    picking_state = fields.Selection(
        related='picking_id.state', string='Transfer Status', store=True)
    currency_id = fields.Many2one(
        'res.currency', string='Currency')
    total_amount = fields.Monetary(
        string='Total', currency_field='currency_id')
    date = fields.Datetime(
        string='Date', required=True, default=fields.Datetime.now, index=True)
    user_id = fields.Many2one(
        'res.users', string='Cashier', default=lambda self: self.env.user)
    line_ids = fields.One2many(
        'cash.denomination.transaction.line', 'transaction_id',
        string='Denomination Lines')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                seq = self.env['ir.sequence'].next_by_code(
                    'cash.denomination.transaction')
                vals['name'] = seq or self.env._('New')
        return super().create(vals_list)


class CashDenominationTransactionLine(models.Model):
    _name = 'cash.denomination.transaction.line'
    _description = 'Cash Denomination Transaction Line'
    _order = 'denomination_value desc'

    transaction_id = fields.Many2one(
        'cash.denomination.transaction',
        string='Transaction', required=True, ondelete='cascade', index=True)
    variant_id = fields.Many2one(
        'product.product', string='Denomination', required=True)
    denomination_value = fields.Float(
        string='Face Value', digits='Product Price')
    count = fields.Integer(string='Notes', required=True)
    subtotal = fields.Monetary(
        string='Subtotal', compute='_compute_subtotal', store=True,
        currency_field='currency_id')
    # reporting convenience fields (related, stored for pivot grouping)
    move_type = fields.Selection(
        related='transaction_id.move_type', store=True, index=True)
    date = fields.Datetime(
        related='transaction_id.date', store=True, index=True)
    user_id = fields.Many2one(
        related='transaction_id.user_id', store=True)
    location_id = fields.Many2one(
        related='transaction_id.location_id', store=True)
    currency_id = fields.Many2one(
        related='transaction_id.currency_id', store=True)

    @api.depends('count', 'denomination_value')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.count * line.denomination_value
