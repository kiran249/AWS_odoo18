from odoo import api, fields, models, _
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta
from odoo.tools import float_compare

# 'in_payment' = payment posted and reconciled, only awaiting bank
# statement matching. For the sale this counts as money received.
SETTLED_PAYMENT_STATES = ('paid', 'in_payment')

class AssetPaymentSchedule(models.Model):
    _name = 'asset.payment.schedule'
    _description = 'Asset Monetisation Payment Schedule Line'
    _order = 'due_date, id'

    order_id = fields.Many2one(
        'sale.order', string='Monetisation Order', required=True,
        ondelete='cascade', copy=False)
    sequence = fields.Integer(string='No.', default=1)
    due_date = fields.Date(string='Due Date', required=True)
    amount = fields.Monetary(string='Amount', required=True)
    currency_id = fields.Many2one(
        related='order_id.currency_id', string='Currency', readonly=True)
    move_id = fields.Many2one(
        'account.move', string='Invoice', copy=False, readonly=True)
    invoice_reference = fields.Char(
        related='move_id.name', string='Invoice Reference', readonly=True)
    invoice_state = fields.Selection(
        related='move_id.state', string='Invoice Status', readonly=True)
    invoice_payment_state = fields.Selection(
        related='move_id.payment_state', string='Payment Status',
        readonly=True)
    payment_id = fields.Many2one(
        'account.payment', string='Payment', copy=False, readonly=True)
    state = fields.Selection(
        [('planned', 'Planned'), ('invoiced', 'Invoiced'),
         ('posted', 'Invoice Posted'), ('received', 'Received'),
         ('cancel', 'Cancelled')],
        string='Status', default='planned', copy=False)
    note = fields.Char(string='Note')

    def action_create_instalment_invoice(self):
        """Create a draft invoice for this single instalment."""
        for line in self:
            if line.move_id:
                raise UserError(_(
                    "Instalment %s already has an invoice.") % line.sequence)
            line._create_instalment_invoice()
        return True

    def _create_instalment_invoice(self):
        self.ensure_one()
        order = self.order_id
        # Build the invoice from the order, then override amount to this
        # instalment and carry the monetisation context.
        product = order.order_line.filtered('asset_id')[:1].product_id \
            or order.order_line[:1].product_id
        asset = order.order_line.filtered('asset_id')[:1].asset_id
        move_vals = {
            'move_type': 'out_invoice',
            'partner_id': order.partner_id.id,
            'invoice_date_due': self.due_date,
            'is_monetisation_invoice': True,
            'monetisation_origin': order.monetisation_type,
            'monetisation_order_id': order.id,
            'effective_date': order.effective_date,
            'invoice_origin': order.name,
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id if product else False,
                'name': _('%s - Instalment %s') % (
                    order.name, self.sequence),
                'quantity': 1,
                'price_unit': self.amount,
                'asset_id': asset.id if asset else False,
            })],
        }
        # Carry segments.
        for i in range(1, 11):
            seg = getattr(order, 'segment%s' % i, False)
            if seg:
                move_vals['segment%s' % i] = seg.id
        move = self.env['account.move'].create(move_vals)
        self.move_id = move.id
        self.state = 'invoiced'
        return move


class SaleOrderPaymentSchedule(models.Model):
    _inherit = 'sale.order'

    payment_schedule_ids = fields.One2many(
        'asset.payment.schedule', 'order_id',
        string='Payment Schedule', copy=False)
    payment_schedule_count = fields.Integer(
        compute='_compute_payment_schedule_count')
    sale_instalment_count = fields.Integer(
        string='Number of Instalments', default=1, copy=False,
        help="For an asset sale: how many invoices the sale is split into. "
             "With more than one, a payment schedule is built on "
             "confirmation and one invoice is created per instalment. The "
             "asset stays 'Sale in Progress' until all of them are paid.")

    @api.depends('payment_schedule_ids.move_id',
                 'payment_schedule_ids.state',
                 'payment_schedule_ids.invoice_state')
    def _compute_invoice_status(self):
        super()._compute_invoice_status()
        for order in self:
            if order.state != 'sale' or order.monetisation_type != 'sale':
                continue
            lines = order.payment_schedule_ids.filtered(
                lambda s: s.state != 'cancel')
            if not lines:
                continue    # single-invoice sale: standard Odoo logic
            if all(s.move_id and s.invoice_state != 'cancel' for s in lines):
                order.invoice_status = 'invoiced'
            else:
                order.invoice_status = 'to invoice'
    
    @api.constrains('sale_instalment_count')
    def _check_sale_instalment_count(self):
        for order in self:
            if order.sale_instalment_count < 1:
                raise UserError(_(
                    "The number of instalments must be at least 1."))

    def _compute_payment_schedule_count(self):
        for order in self:
            order.payment_schedule_count = len(order.payment_schedule_ids)

    def action_compute_payment_schedule(self):
        """Generate planned schedule lines on the rental/lease order.
        Sale is single-invoice and does not use instalments."""
        self.ensure_one()
        if self.monetisation_type not in ('rental', 'lease', 'sale'):
            raise UserError(_(
                "The payment schedule applies to rental, lease and sale orders."))
        if self.state != 'sale':
            raise UserError(_(
                "Confirm the order before computing the payment schedule."))
        # Clear existing planned (not-yet-invoiced) lines.
        self.payment_schedule_ids.filtered(
            lambda s: s.state == 'planned').unlink()

        total = self.amount_total
        vals_list = []
        if self.monetisation_type == 'lease':
            count, step_kwargs = self._lease_instalment_plan()
            start = self.lease_start or fields.Date.today()
            per = round(total / count, 2) if count else total
            running = 0.0
            for i in range(count or 1):
                amt = per if i < count - 1 else round(total - running, 2)
                running += amt
                vals_list.append({
                    'order_id': self.id,
                    'sequence': i + 1,
                    'due_date': start + relativedelta(
                        **{k: v * i for k, v in step_kwargs.items()}),
                    'amount': amt,
                })
        elif self.monetisation_type == 'sale':
            count = max(1, self.sale_instalment_count or 1)
            start = self.effective_date or fields.Date.today()
            per = round(total / count, 2)
            running = 0.0
            for i in range(count):
                amt = per if i < count - 1 else round(total - running, 2)
                running += amt
                vals_list.append({
                    'order_id': self.id,
                    'sequence': i + 1,
                    'due_date': start + relativedelta(months=i),
                    'amount': amt,
                })
        else:  # rental
            count, step_kwargs = self._rental_instalment_plan()
            start = (self.rental_start.date()
                     if self.rental_start else fields.Date.today())
            per = round(total / count, 2) if count else total
            running = 0.0
            for i in range(count or 1):
                amt = per if i < count - 1 else round(total - running, 2)
                running += amt
                vals_list.append({
                    'order_id': self.id,
                    'sequence': i + 1,
                    'due_date': start + relativedelta(
                        **{k: v * i for k, v in step_kwargs.items()}),
                    'amount': amt,
                })
        self.env['asset.payment.schedule'].create(vals_list)
        return True

    def _sale_paid_amount(self):
        """Total of the fully paid, posted customer invoices of this order."""
        self.ensure_one()
        invoices = self.env['account.move'].search([
            ('monetisation_order_id', '=', self.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', SETTLED_PAYMENT_STATES),
        ])
        return sum(invoices.mapped('amount_total'))

    def _check_sale_settled(self):
        """Asset sale: show each paid instalment as Received and, once the
        paid invoices cover the order total (all instalments paid), move the
        asset(s) from Sale in Progress to Sold."""
        for order in self.filtered(
                lambda o: o.monetisation_type == 'sale' and o.state == 'sale'):
            order.payment_schedule_ids.filtered(
                lambda s: s.state not in ('received', 'cancel') and s.move_id
                and s.move_id.state == 'posted'
                and s.move_id.payment_state in SETTLED_PAYMENT_STATES
            ).write({'state': 'received'})
            assets = order.order_line.mapped('asset_id').filtered(
                lambda a: a.encumbrance == 'sale_in_progress'
                and a.monetisation_order_id == order)
            if not assets:
                continue
            lines = order.payment_schedule_ids.filtered(
                lambda s: s.state != 'cancel')
            if lines:
                if any(s.state != 'received' for s in lines):
                    continue
            elif float_compare(
                    order._sale_paid_amount(), order.amount_total,
                    precision_rounding=order.currency_id.rounding) < 0:
                continue
            for asset in assets:
                # 'state' is workflow-guarded on asset.asset; use the
                # sanctioned _eh_workflow_write.
                asset._eh_workflow_write({
                    'encumbrance': 'sold',
                    'state': 'disposed',
                    'disposal_date': order.effective_date
                    or fields.Date.today(),
                })
            order.message_post(body=_(
                "Payment fully received. The asset(s) are now marked as Sold."))
    
    def _action_cancel(self):
        sales = self.filtered(
            lambda o: o.is_monetisation and o.monetisation_type == 'sale')
        for order in sales:
            assets = order.order_line.mapped('asset_id').filtered(
                lambda a: a.monetisation_order_id == order)
            if any(a.encumbrance == 'sold' for a in assets):
                raise UserError(_(
                    "This sale is settled and the asset is sold; it cannot be "
                    "cancelled."))
            if self.env['account.move'].search_count([
                    ('monetisation_order_id', '=', order.id),
                    ('state', '=', 'posted')]):
                raise UserError(_(
                    "This sale has posted invoices. Cancel or reverse them "
                    "before cancelling the order."))
        res = super()._action_cancel()
        for order in sales:
            # drop the unposted instalment invoices
            self.env['account.move'].search([
                ('monetisation_order_id', '=', order.id),
                ('state', '=', 'draft')]).button_cancel()
            order.payment_schedule_ids.filtered(
                lambda s: s.state != 'received').write({'state': 'cancel'})
            order.order_line.mapped('asset_id').filtered(
                lambda a: a.encumbrance == 'sale_in_progress'
                and a.monetisation_order_id == order).write({
                    'encumbrance': 'none', 'monetisation_order_id': False})
        return res
    
    def action_generate_instalment_invoices(self):
        """Create draft invoices for all planned instalments at once."""
        self.ensure_one()
        lines = self.payment_schedule_ids.filtered(
            lambda s: s.state == 'planned' and not s.move_id)
        if not lines:
            raise UserError(_(
                "There are no planned instalments to invoice."))
        for line in lines:
            line._create_instalment_invoice()
        return True


class AccountMoveInstalment(models.Model):
    _inherit = 'account.move'

    schedule_line_id = fields.Many2one(
        'asset.payment.schedule', string='Schedule Instalment',
        copy=False, readonly=True)

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        for move in posted:
            line = self.env['asset.payment.schedule'].search(
                [('move_id', '=', move.id)], limit=1)
            if line:
                move._generate_instalment_payment(line)
                line.state = 'posted'
        return posted

    def _generate_instalment_payment(self, line):
        """Create one draft inbound payment for this instalment invoice
        when it is posted (cash-basis: request created on posting)."""
        self.ensure_one()
        if line.payment_id:
            return
        journal = self.env['account.journal'].search(
            [('type', 'in', ('bank', 'cash')),
             ('company_id', '=', self.company_id.id)], limit=1)
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner_id.id,
            'amount': line.amount,
            'date': line.due_date,
            'memo': _('Instalment %s - %s') % (line.sequence, self.name),
            'journal_id': journal.id if journal else False,
        })
        line.payment_id = payment.id
        return payment
