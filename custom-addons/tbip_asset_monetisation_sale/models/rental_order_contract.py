from odoo import api, fields, models, _
from odoo.exceptions import UserError


class RentalOrderContract(models.Model):
    _name = "rental.order.contract"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Rental Order Contract'
    _rec_name = 'reference_no'

    reference_no = fields.Char(
        string='Reference', copy=False, readonly=True,
        default=lambda self: _('New'))
    partner_id = fields.Many2one('res.partner', string='Counterparty')
    product_id = fields.Many2one(
        'product.product', string='Product')
    asset_id = fields.Many2one('asset.asset', string='Asset')
    qty = fields.Float(string='Quantity')
    periodicity_unit = fields.Selection(
        [('hourly', 'Hourly'), ('daily', 'Daily'),
         ('weekly', 'Weekly'), ('monthly', 'Monthly'),
         ('quarterly', 'Quarterly'), ('semi_annual', 'Semi-Annually'),
         ('yearly', 'Yearly')],
        string='Periodicity Unit')
    currency_id = fields.Many2one(
        'res.currency', string="Currency",
        related='company_id.currency_id')
    unit_price = fields.Monetary(string='Unit Price')
    security_amount = fields.Monetary(string='Security Amount')
    date_start = fields.Datetime(string='Start Date')
    date_end = fields.Datetime(string='End Date')
    sale_order_id = fields.Many2one('sale.order', string='Rental Order')
    rental_order_line_id = fields.Many2one(
        'sale.order.line', string='Rental Line')
    company_id = fields.Many2one(
        'res.company', required=True,
        default=lambda self: self.env.company, string='Company')
    contract_status = fields.Selection(
        [('new', 'New'), ('confirmed', 'Confirmed'),
         ('expired', 'Expired'), ('cancel', 'Cancelled')],
        string='Contract Status', default='new', tracking=True)

    @api.onchange('date_start', 'date_end')
    def _onchange_date_start(self):
        if self.date_start and self.date_end \
                and self.date_start > self.date_end:
            raise UserError(_(
                'The end date must be after or the same as the start date'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('reference_no', _('New')) == _('New'):
                vals['reference_no'] = self.env['ir.sequence'].next_by_code(
                    'rental.order.contract') or _('New')
        return super().create(vals_list)

    def action_confirm_contract(self):
        self.contract_status = 'confirmed'

    def action_reset_contract(self):
        self.contract_status = 'new'

    def action_cancel_contract(self):
        self.contract_status = 'cancel'

    def _contract_expiration(self):
        contracts = self.search(
            [('contract_status', 'not in', ['expired', 'cancel'])])
        for rec in contracts:
            if rec.date_end and rec.date_end.date() < fields.date.today():
                rec.contract_status = 'expired'
