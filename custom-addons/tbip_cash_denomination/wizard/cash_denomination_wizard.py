import json

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare


class CashDenominationWizard(models.TransientModel):
    _name = 'cash.denomination.wizard'
    _description = 'Cash Denomination Entry Wizard'

    payment_id = fields.Many2one('account.payment', string='Payment')
    cash_direction = fields.Selection(
        [('inbound', 'Receipt (Inbound)'),
         ('outbound', 'Payment (Outbound)')],
        string='Type', required=True)
    partner_id = fields.Many2one('res.partner', string='Partner')
    currency_id = fields.Many2one('res.currency', string='Currency', required=True)
    # Kept for compatibility only: denominations now come from the
    # Currency Denomination Master of the payment currency.
    product_tmpl_id = fields.Many2one('product.template', string='Cash Item')
    location_id = fields.Many2one(
        'stock.location', string='Treasury Location', required=True,
        domain="[('usage', '=', 'internal')]")
    expected_amount = fields.Monetary(
        string='Payment Amount', currency_field='currency_id')
    computed_total = fields.Monetary(
        string='Entered Total', compute='_compute_total',
        currency_field='currency_id')
    difference = fields.Monetary(
        string='Difference', compute='_compute_total',
        currency_field='currency_id')
    line_ids = fields.One2many(
        'cash.denomination.wizard.line', 'wizard_id', string='Denominations')
    location_domain = fields.Char(
        compute='_compute_location_domain',
        default='[["usage", "=", "internal"], ["is_cash_treasury", "=", true]]')
    
    @api.depends('payment_id')
    def _compute_location_domain(self):
        loc_fields = self.env['stock.location']._fields
        for wiz in self:
            domain = [('usage', '=', 'internal'), ('is_cash_treasury', '=', True)]
            if wiz.payment_id:
                pay_fields = wiz.payment_id._fields
                for i in range(1, 11):
                    fname = f'segment{i}'
                    if fname in loc_fields and fname in pay_fields:
                        val = wiz.payment_id[fname]
                        domain.append((fname, '=', val.id if val else False))
            wiz.location_domain = json.dumps(domain)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        params = self.env['ir.config_parameter'].sudo()
        loc_id = int(params.get_param(
            'tbip_cash_denomination.treasury_location_id', 0))
        if loc_id and not res.get('location_id'):
            res['location_id'] = loc_id
        if not res.get('currency_id'):
            res['currency_id'] = self.env.context.get('default_currency_id') \
                or self.env.company.currency_id.id
        payment_id = res.get('payment_id') or \
            self.env.context.get('default_payment_id')
        if res.get('currency_id') and res.get('location_id') \
                and not res.get('line_ids'):
            res['line_ids'] = self._prepare_lines(
                res['currency_id'], res['location_id'],
                payment_id)
        return res

    @api.model
    def _get_prior_counts(self, payment_id):
        """Map variant_id -> previously entered count, from the existing
        (draft) denomination transaction for this payment, if any."""
        if not payment_id:
            return {}
        tx = self.env['cash.denomination.transaction'].search(
            [('payment_id', '=', payment_id)], order='id desc', limit=1)
        return {line.variant_id.id: line.count for line in tx.line_ids}

    @api.model
    def _get_denomination_products(self, currency_id):
        """Active denominations of the currency (Currency Denomination
        Master) -> their stock products."""
        return self.env['cash.currency.denomination'].search([
            ('currency_id', '=', currency_id),
        ]).mapped('product_id')

    @api.model
    def _prepare_lines(self, currency_id, location_id, payment_id=None):
        location = self.env['stock.location'].browse(location_id)
        variants = self._get_denomination_products(currency_id)
        variants = variants.sorted(
            key=lambda v: v.denomination_value, reverse=True)
        prior = self._get_prior_counts(payment_id)
        return [
            (0, 0, {
                'variant_id': v.id,
                'denomination_value': v.denomination_value,
                'available': v._get_on_hand_qty(location),
                'count': prior.get(v.id, 0),
            })
            for v in variants
        ]

    @api.onchange('currency_id', 'location_id')
    def _onchange_product_location(self):
        if self.currency_id and self.location_id:
            self.line_ids = [(5, 0, 0)] + self._prepare_lines(
                self.currency_id.id, self.location_id.id,
                self.payment_id.id)

    @api.depends('line_ids.subtotal', 'expected_amount')
    def _compute_total(self):
        for wiz in self:
            total = sum(wiz.line_ids.mapped('subtotal'))
            wiz.computed_total = total
            wiz.difference = total - wiz.expected_amount

    def _counterpart_location(self):
        params = self.env['ir.config_parameter'].sudo()
        loc_id = int(params.get_param(
            'tbip_cash_denomination.counterpart_location_id', 0))
        if not loc_id:
            raise UserError(self.env._(
                'Counterpart (virtual) location is not configured. '
                'Set it in Settings > Cash Denomination.'))
        return self.env['stock.location'].browse(loc_id)

    def _validate(self):
        self.ensure_one()
        if not self.line_ids:
            raise ValidationError(self.env._(
                'No cash denominations are configured for %(currency)s. Ask '
                'the treasury manager to add them under Accounting > '
                'Configuration > Currencies.',
                currency=self.currency_id.name))
        negative = self.line_ids.filtered(lambda l: l.count < 0)
        if negative:
            raise ValidationError(self.env._(
                'Denomination counts cannot be negative. Correct: %(names)s.',
                names=', '.join(negative.mapped('variant_id.display_name'))))
        if not any(l.count > 0 for l in self.line_ids):
            raise ValidationError(self.env._(
                'Enter at least one denomination count.'))
        precision = self.currency_id.decimal_places or 2
        if float_compare(self.computed_total, self.expected_amount,
                         precision_digits=precision) != 0:
            raise ValidationError(self.env._(
                'Entered total (%(total)s) does not match the payment '
                'amount (%(amount)s).',
                total=self.computed_total, amount=self.expected_amount))
        if self.cash_direction == 'outbound':
            for line in self.line_ids:
                if line.count > line.available:
                    raise ValidationError(self.env._(
                        'Not enough %(name)s notes. Requested %(req)s, '
                        'available %(avail)s.',
                        name=line.variant_id.display_name,
                        req=line.count, avail=int(line.available)))

    def _get_picking_type(self):
        """Operation type for this direction, from settings."""
        params = self.env['ir.config_parameter'].sudo()
        key = ('tbip_cash_denomination.receipt_picking_type_id'
               if self.cash_direction == 'inbound'
               else 'tbip_cash_denomination.payment_picking_type_id')
        pt_id = int(params.get_param(key, 0))
        if not pt_id:
            raise UserError(self.env._(
                'The Cash %(dir)s operation type is not configured. '
                'Set it in Settings > Cash Denomination.',
                dir='Receipt' if self.cash_direction == 'inbound' else 'Payment'))
        return self.env['stock.picking.type'].browse(pt_id)

    def _create_picking(self):
        """Create a DRAFT internal-transfer picking with one move per
        denomination. Stock is NOT moved here — it changes only when the
        picking is validated (through tier validation, if defined)."""
        self.ensure_one()
        picking_type = self._get_picking_type()
        counterpart = self._counterpart_location()
        if self.cash_direction == 'inbound':
            src, dest = counterpart, self.location_id
        else:
            src, dest = self.location_id, counterpart
        # picking-type defaults win if set, else fall back to our locations
        src = picking_type.default_location_src_id or src
        dest = picking_type.default_location_dest_id or dest

        move_vals = []
        for line in self.line_ids.filtered(lambda l: l.count > 0):
            move_vals.append((0, 0, {
                'name': line.variant_id.display_name,
                'product_id': line.variant_id.id,
                'product_uom_qty': line.count,
                'product_uom': line.variant_id.uom_id.id,
                'location_id': src.id,
                'location_dest_id': dest.id,
                # Pre-fill the done quantity so the transfer can be validated
                # without the cashier editing the Operations tab (which is
                # locked read-only after tier approval).
                'quantity': line.count,
                'picked': True,
                'move_line_ids': [(0, 0, {
                    'product_id': line.variant_id.id,
                    'product_uom_id': line.variant_id.uom_id.id,
                    'location_id': src.id,
                    'location_dest_id': dest.id,
                    'quantity': line.count,
                })],
            }))
        # Build with a context free of default_* keys so wizard defaults
        # (e.g. default_currency_id) don't leak into stock.picking.create.
        clean_env = self.env['stock.picking'].with_context({
            k: v for k, v in self.env.context.items()
            if not k.startswith('default_')
        })
        picking_vals = {
            'picking_type_id': picking_type.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'partner_id': self.partner_id.id or False,
            'origin': self.payment_id.name or self.env._('Cash Denomination'),
            'cash_payment_id': self.payment_id.id or False,
            'move_ids': move_vals,
        }
        picking_vals.update(self._segment_vals_from_payment())
        picking = clean_env.create(picking_vals)
        return picking

    def _segment_fields(self):
        """Analytic segment fields (segment1..segment10) that exist on both
        account.payment and stock.picking. Generic so it survives renames or
        added/removed segments."""
        if not self.payment_id:
            return []
        picking_fields = self.env['stock.picking']._fields
        payment_fields = self.payment_id._fields
        return [
            f'segment{i}' for i in range(1, 11)
            if f'segment{i}' in picking_fields and f'segment{i}' in payment_fields
        ]

    def _segment_vals_from_payment(self):
        """Copy the payment's analytic segments onto the picking."""
        self.ensure_one()
        vals = {}
        if not self.payment_id:
            return vals
        for field in self._segment_fields():
            value = self.payment_id[field]
            # many2one -> id, else raw value
            vals[field] = value.id if hasattr(value, 'id') else value
        return vals

    def _create_transaction(self, picking):
        self.ensure_one()
        lines = [
            (0, 0, {
                'variant_id': l.variant_id.id,
                'denomination_value': l.denomination_value,
                'count': l.count,
            })
            for l in self.line_ids.filtered(lambda l: l.count > 0)
        ]
        return self.env['cash.denomination.transaction'].create({
            'payment_id': self.payment_id.id,
            'picking_id': picking.id,
            'move_type': self.cash_direction,
            'partner_id': self.partner_id.id,
            'location_id': self.location_id.id,
            'currency_id': self.currency_id.id,
            'total_amount': self.computed_total,
            'line_ids': lines,
        })

    def _clear_existing(self):
        """Remove any existing draft transfer + denomination record for this
        payment, so re-confirming replaces rather than duplicates. Only allowed
        while the existing transfer has not been validated (Done)."""
        self.ensure_one()
        if not self.payment_id:
            return
        # sudo: cashiers (Invoicing group) have no unlink right on the
        # transaction model or on draft pickings; the state check below is
        # the control.
        existing = self.env['cash.denomination.transaction'].sudo().search(
            [('payment_id', '=', self.payment_id.id)])
        for tx in existing:
            picking = tx.picking_id
            if picking and picking.state == 'done':
                raise UserError(self.env._(
                    'The cash transfer for this payment is already validated '
                    'and cannot be replaced.'))
            if picking and picking.state not in ('draft', 'cancel'):
                # cancel a confirmed-but-not-done picking before removing
                picking.action_cancel()
            if picking:
                picking.unlink()
            tx.unlink()

    def action_confirm(self):
        self.ensure_one()
        self._validate()
        # Replace any existing draft transfer/record for this payment.
        self._clear_existing()
        picking = self._create_picking()
        self._create_transaction(picking)
        # Do NOT redirect. The draft transfer is reachable from the payment's
        # smart button; the cashier validates it there before confirming the
        # payment.
        return {'type': 'ir.actions.act_window_close'}


class CashDenominationWizardLine(models.TransientModel):
    _name = 'cash.denomination.wizard.line'
    _description = 'Cash Denomination Entry Line'
    _order = 'denomination_value desc'

    wizard_id = fields.Many2one(
        'cash.denomination.wizard', string='Wizard',
        required=True, ondelete='cascade')
    variant_id = fields.Many2one(
        'product.product', string='Denomination', required=True)
    denomination_value = fields.Float(
        string='Face Value', digits='Product Price')
    available = fields.Float(string='On Hand')
    count = fields.Integer(string='Notes')
    subtotal = fields.Monetary(
        string='Subtotal', compute='_compute_subtotal',
        currency_field='currency_id')
    currency_id = fields.Many2one(related='wizard_id.currency_id')

    @api.depends('count', 'denomination_value')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.count * line.denomination_value
