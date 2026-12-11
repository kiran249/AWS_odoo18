from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    denomination_transaction_ids = fields.One2many(
        'cash.denomination.transaction', 'payment_id',
        string='Denomination Transactions')
    # The single cash internal-transfer picking linked to this payment.
    denomination_picking_id = fields.Many2one(
        'stock.picking', string='Cash Transfer', copy=False,
        compute='_compute_denomination_picking_id',
        search='_search_denomination_picking_id')
    denomination_picking_state = fields.Selection(
        related='denomination_picking_id.state', string='Cash Transfer Status')
    denomination_transfer_count = fields.Integer(
        string='Cash Transfers', compute='_compute_denomination_picking_id')
    is_cash_journal = fields.Boolean(
        string='Is Cash Journal', compute='_compute_is_cash_journal',
        help='True when the selected journal is of type Cash. Gates all '
             'denomination buttons and validations.')

    partner_allow_cash = fields.Boolean(
        related="partner_id.commercial_partner_id.allow_cash_payment_mode",
        string="Vendor Allows Cash mode payments",
    )

    segment1_allow_cash = fields.Boolean(
        string="Organisation Allows Cash mode payments",)

    is_cash_payment_mode = fields.Boolean(
        string="Is Cash Payment Mode",
        compute="_compute_is_cash_payment_mode",
    )

    cash_reconcile_line_ids = fields.Many2many(
        'account.move.line', 'cash_payment_reconcile_rel',
        'payment_id', 'line_id', string='Invoice Lines to Settle',
        copy=False,
        help='Invoice lines to reconcile when this cash payment is posted.')
    
    cash_reversal_picking_id = fields.Many2one(
        'stock.picking', string='Cash Reversal', copy=False, readonly=True)

    @api.depends("payment_mode", "payment_mode.payment_category")
    def _compute_is_cash_payment_mode(self):
        for pay in self:
            pay.is_cash_payment_mode = (
                pay.payment_mode.payment_category == "cash")

    @api.depends('journal_id', 'journal_id.type')
    def _compute_is_cash_journal(self):
        for payment in self:
            payment.is_cash_journal = payment.journal_id.type == 'cash'

    @api.depends('denomination_transaction_ids',
                 'denomination_transaction_ids.picking_id')
    def _compute_denomination_picking_id(self):
        for payment in self:
            picking = self.env['stock.picking'].search(
                [('cash_payment_id', '=', payment.id)],
                order='id desc', limit=1)
            payment.denomination_picking_id = picking
            payment.denomination_transfer_count = 1 if picking else 0

    def _search_denomination_picking_id(self, operator, value):
        """Allow searching payments by their cash transfer (needed so Odoo can
        find the payments to refresh when a transfer's state changes)."""
        if operator in ('=', '!=') and not value:
            payment_ids = self.env['stock.picking'].search(
                [('cash_payment_id', '!=', False)]).mapped('cash_payment_id').ids
            return [('id', 'not in' if operator == '=' else 'in', payment_ids)]
        pickings = self.env['stock.picking'].search(
            [('id', operator, value), ('cash_payment_id', '!=', False)])
        return [('id', 'in', pickings.mapped('cash_payment_id').ids)]
    
    def action_open_denomination_wizard(self):
        self.ensure_one()
        if not self._is_cash_journal_payment():
            raise UserError(self.env._(
                'Cash denominations apply only to payments on a Cash '
                'journal. This payment uses the %(journal)s journal.',
                journal=self.journal_id.display_name))
        if not self.env['cash.currency.denomination'].search_count(
                [('currency_id', '=', self.currency_id.id)]):
            raise UserError(self.env._(
                'No cash denominations are configured for %(currency)s. Ask '
                'the treasury manager to add them under Accounting > '
                'Configuration > Currencies.',
                currency=self.currency_id.name))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Cash Denominations'),
            'res_model': 'cash.denomination.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_id': self.id,
                'default_cash_direction': self.payment_type,
                'default_expected_amount': self.amount,
                'default_partner_id': self.partner_id.id,
                'default_currency_id': self.currency_id.id,
            },
        }

    def action_view_denomination_transfer(self):
        """Open the linked draft cash transfer directly."""
        self.ensure_one()
        if not self.denomination_picking_id:
            raise UserError(self.env._('No cash transfer exists yet. '
                                       'Use the Cash Denominations button.'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Cash Transfer'),
            'res_model': 'stock.picking',
            'res_id': self.denomination_picking_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _has_cash_denomination(self):
        """True when this payment goes through the denomination process."""
        self.ensure_one()
        return bool(self.denomination_transaction_ids) or bool(
            self.env['stock.picking'].search_count(
                [('cash_payment_id', '=', self.id)]))

    def _is_cash_journal_payment(self):
        """True only when this payment's journal is of type 'cash'. Every
        denomination validation and button is gated on this, so the process
        never triggers for bank or other journal payments."""
        self.ensure_one()
        return self.journal_id.type == 'cash'

    def _check_cash_denomination_complete(self):
        for payment in self:
            if not payment._is_cash_journal_payment():
                continue
            tx = payment.denomination_transaction_ids.sorted('id')[-1:]
            if not tx:
                raise UserError(payment.env._(
                    'Cash denominations are mandatory for payments on a Cash '
                    'journal. Use the Cash Denominations button on %(name)s '
                    'before confirming.', name=payment.display_name))
    
    def _force_validate_cash_transfer(self, picking):
        """Strictly backend validation of the cash transfer, bypassing tier
        validation. Confirming the payment IS the control point, so the
        transfer is forced to Done here regardless of any tier definition on
        stock.picking.

        We avoid button_validate (whose stock tier override raises "transfers
        require approval before they can be validated") and instead:
          - ensure move-line done quantities are set (they are pre-filled at
            transfer creation), then
          - complete the moves with _action_done, under both sudo and the
            tier framework's skip_validation_check context so no approval
            guard fires.
        """
        picking_ctx = picking.sudo().with_context(
            skip_validation_check=True,
            skip_check_state_condition=True,
            skip_backorder=True,
            skip_immediate=True,
        )
        # Make sure the picking is confirmed/assigned so moves are actionable.
        if picking_ctx.state == 'draft':
            picking_ctx.action_confirm()
        if picking_ctx.state not in ('done', 'cancel'):
            picking_ctx.action_assign()
        # Complete the transfer directly.
        if picking_ctx.state not in ('done', 'cancel'):
            picking_ctx._action_done()

    def _validate_cash_transfer(self, require=False):
        """Auto-validate the linked cash transfer (both receipt and payment
        directions) when the payment is confirmed. The transfer is forced to
        Done as a strictly backend operation, bypassing tier validation.

        Strictly a no-op for non-cash journals and payments that never went
        through the denomination process.
        """
        if require:
            self._check_cash_denomination_complete()
        for payment in self:
            if not payment._is_cash_journal_payment():
                continue
            if not payment._has_cash_denomination():
                continue
            picking = payment.denomination_picking_id
            if not picking:
                raise UserError(payment.env._(
                    'Create the cash transfer via Cash Denominations '
                    'before confirming this payment.'))
            if picking.state == 'done':
                continue
            payment._force_validate_cash_transfer(picking)
            if picking.sudo().state != 'done':
                raise UserError(payment.env._(
                    'The cash transfer %(name)s could not be validated '
                    'automatically. Current status: %(state)s.',
                    name=picking.name, state=picking.sudo().state))

    def action_post(self):
        self._validate_cash_transfer()
        res = super().action_post()
        self._reconcile_pending_invoice_lines()
        return res

    def _reconcile_pending_invoice_lines(self):
        """After a cash payment from the Pay wizard is posted, settle the
        invoice(s) it was created for."""
        domain = [
            ('parent_state', '=', 'posted'),
            ('account_type', 'in', self._get_valid_payment_account_types()),
            ('reconciled', '=', False),
        ]
        for payment in self:
            lines = payment.cash_reconcile_line_ids.filtered(
                lambda l: not l.reconciled)
            if not lines or not payment.move_id:
                continue
            payment_lines = payment.move_id.line_ids.filtered_domain(domain)
            for account in payment_lines.account_id:
                (payment_lines + lines).filtered_domain([
                    ('account_id', '=', account.id),
                    ('reconciled', '=', False),
                    ('parent_state', '=', 'posted'),
                ]).reconcile()
            lines.move_id.matched_payment_ids = [Command.link(payment.id)]
            payment.cash_reconcile_line_ids = [Command.clear()]

    # The final confirm/pay step. The transfer is auto-validated to reach
    # 'paid'. 'pending_approval' / 'approved' are excluded so Request Approval
    # and Approve are NOT affected.
    _CASH_CONFIRM_STATES = ('paid',)

    def write(self, vals):
        """Auto-validate the linked transfer only when the payment is moved to
        the final Paid state (the Confirm/Pay button), not on Request Approval
        or Approve."""
        new_state = vals.get('state')
        if new_state in self._CASH_CONFIRM_STATES:
            self._validate_cash_transfer(require=True)
        return super().write(vals)
    
    # methods for validating payment mode as cash with cash enabled organisations

    def _reverse_cash_transfer(self):
        """Give the notes back to stock when a paid cash payment is
        cancelled, with a reverse transfer of the same notes."""
        for payment in self:
            picking = payment.denomination_picking_id
            if (not picking or picking.state != 'done'
                    or payment.cash_reversal_picking_id
                    or picking.move_ids.returned_move_ids.filtered(
                        lambda m: m.state == 'done')):
                continue
            moves = picking.move_ids.filtered(lambda m: m.quantity)
            # A cancelled receipt takes its notes out of the safe again:
            # refuse if they are no longer there.
            if payment.payment_type == 'inbound':
                for m in moves:
                    if m.product_id._get_on_hand_qty(
                            picking.location_dest_id) < m.quantity:
                        raise UserError(_(
                            "Cannot cancel: the %(note)s notes received with "
                            "this payment are no longer in the safe.",
                            note=m.product_id.display_name))
            rev = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking.picking_type_id.id,
                'location_id': picking.location_dest_id.id,
                'location_dest_id': picking.location_id.id,
                'partner_id': picking.partner_id.id,
                'origin': _('Reversal of %s') % picking.name,
                'move_ids': [(0, 0, {
                    'name': m.product_id.display_name,
                    'product_id': m.product_id.id,
                    'product_uom_qty': m.quantity,
                    'product_uom': m.product_uom.id,
                    'quantity': m.quantity,
                    'picked': True,
                    'location_id': picking.location_dest_id.id,
                    'location_dest_id': picking.location_id.id,
                }) for m in moves],
            })
            payment._force_validate_cash_transfer(rev)
            payment.cash_reversal_picking_id = rev
    
    def action_cancel(self):
        res = super().action_cancel()
        self._reverse_cash_transfer()
        return res
    
    @api.onchange("partner_id")
    def _onchange_partner_cash_mode(self):
        if (self.partner_id and self.payment_mode
                and self.payment_mode.payment_category == "cash"
                and not self.partner_id.commercial_partner_id.allow_cash_payment_mode):
            self.payment_mode = False
            return {"warning": {
                "title": _("Cash mode cleared"),
                "message": _(
                    "%s does not support cash payments, so the cash payment mode "
                    "was removed. Please choose another payment mode."
                ) % self.partner_id.display_name,
            }}

    @api.constrains("partner_id", "payment_mode")
    def _check_cash_payment_mode(self):
        for pay in self:
            if (pay.partner_id and pay.payment_mode
                    and pay.payment_mode.payment_category == "cash"
                    and not pay.partner_id.commercial_partner_id.allow_cash_payment_mode):
                raise ValidationError(_(
                    "Cash payment mode is not allowed for vendor %s. "
                    "Choose a non-cash payment mode, or enable it on the vendor.",
                    pay.partner_id.display_name))
