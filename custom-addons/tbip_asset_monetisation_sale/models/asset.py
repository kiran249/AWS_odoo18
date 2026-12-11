from odoo import models, fields, api, _
from odoo.exceptions import UserError


class AssetAsset(models.Model):
    _inherit = 'asset.asset'

    encumbrance = fields.Selection(
        [('none', 'None'), ('sale_in_progress', 'Sale in Progress'),
         ('sold', 'Sold'), ('leased', 'Leased'), ('rented', 'Rented')],
        string='Encumbrance', default='none', tracking=True,
        help="Commercial state of this asset. 'Sold' assets cannot be "
             "leased or rented; leased/rented assets cannot be sold. The "
             "asset remains owned and continues to depreciate while "
             "leased or rented.",
    )
    sale_order_ids = fields.One2many(
        'sale.order.line', 'asset_id', string='Monetisation Lines',
    )
    monetisation_order_id = fields.Many2one(
        'sale.order', string='Monetisation Transaction', copy=False,
        readonly=True,
        help="The confirmed sale/rental transaction that marked this asset.",
    )
    sale_order_count = fields.Integer(compute='_compute_monetisation_count')
    rental_order_count = fields.Integer(compute='_compute_monetisation_count')
    lease_order_count = fields.Integer(compute='_compute_monetisation_count')
    latest_monetisation_ref = fields.Char(
        string='Latest Monetisation', compute='_compute_monetisation_count')

    @api.depends('sale_order_ids', 'sale_order_ids.order_id.is_monetisation',
                 'sale_order_ids.order_id.name',
                 'sale_order_ids.order_id.monetisation_type')
    def _compute_monetisation_count(self):
        sale_data = {}
        rental_data = {}
        lease_data = {}
        latest = {}
        if self.ids:
            lines = self.env['sale.order.line'].search(
                [('asset_id', 'in', self.ids),
                 ('order_id.is_monetisation', '=', True)],
                order='id desc')
            for line in lines:
                aid = line.asset_id.id
                mtype = line.order_id.monetisation_type
                if mtype == 'sale':
                    sale_data[aid] = sale_data.get(aid, 0) + 1
                elif mtype == 'rental':
                    rental_data[aid] = rental_data.get(aid, 0) + 1
                elif mtype == 'lease':
                    lease_data[aid] = lease_data.get(aid, 0) + 1
                latest.setdefault(aid, line.order_id.name)
        for rec in self:
            rec.sale_order_count = sale_data.get(rec.id, 0)
            rec.rental_order_count = rental_data.get(rec.id, 0)
            rec.lease_order_count = lease_data.get(rec.id, 0)
            rec.latest_monetisation_ref = latest.get(rec.id, '')

    def _view_monetisations_by_type(self, mon_type, title):
        self.ensure_one()
        order_ids = self.env['sale.order.line'].search(
            [('asset_id', '=', self.id),
             ('order_id.is_monetisation', '=', True),
             ('order_id.monetisation_type', '=', mon_type)]
        ).mapped('order_id').ids
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', order_ids)],
        }

    def action_view_sale_orders(self):
        return self._view_monetisations_by_type('sale', _('Asset Sales'))

    def action_view_rental_orders(self):
        return self._view_monetisations_by_type('rental', _('Asset Rentals'))

    def action_view_lease_orders(self):
        return self._view_monetisations_by_type('lease', _('Asset Leases'))

    # ---- Monetisation create-buttons (item 2) ----
    can_start_monetisation = fields.Boolean(
        compute='_compute_can_start_monetisation')

    @api.depends('state', 'encumbrance', 'monetisation_order_id',
                 'monetisation_order_id.rental_end',
                 'monetisation_order_id.lease_end')
    def _compute_can_start_monetisation(self):
        today = fields.Date.today()
        for rec in self:
            allowed = rec.state == 'running'
            # If currently rented/leased, only allow again once the period
            # is over.
            if rec.encumbrance in ('rented', 'leased') \
                    and rec.monetisation_order_id:
                order = rec.monetisation_order_id
                end = None
                if rec.encumbrance == 'rented' and order.rental_end:
                    end = order.rental_end.date()
                elif rec.encumbrance == 'leased' and order.lease_end:
                    end = order.lease_end
                allowed = bool(end and end < today)
            elif rec.encumbrance in ('sold', 'sale_in_progress'):
                allowed = False
            rec.can_start_monetisation = allowed

    def _check_can_monetise(self, target_type):
        """Enforce mutual-exclusion combinations."""
        self.ensure_one()
        if self.state != 'running':
            raise UserError(_(
                "Only running assets can be monetised."))
        if self.encumbrance == 'sold':
            raise UserError(_(
                "This asset is already sold and cannot be monetised again."))
        if self.encumbrance == 'sale_in_progress':
            raise UserError(_(
                "This asset has a sale in progress and cannot be monetised again."))
        if self.encumbrance in ('rented', 'leased'):
            order = self.monetisation_order_id
            end = None
            if self.encumbrance == 'rented' and order and order.rental_end:
                end = order.rental_end.date()
            elif self.encumbrance == 'leased' and order and order.lease_end:
                end = order.lease_end
            if not (end and end < fields.Date.today()):
                raise UserError(_(
                    "This asset is currently %s. You can start a new "
                    "monetisation only after the current period is over."
                ) % dict(self._fields['encumbrance'].selection).get(
                    self.encumbrance))

    def _open_monetisation_order(self, mon_type):
        self.ensure_one()
        self._check_can_monetise(mon_type)
        order = self.env['sale.order'].create({
            'is_monetisation': True,
            'monetisation_type': mon_type,
            'partner_id': self.partner_id.id or False,
            'segment1': self.segment1.id or False,
            'order_line': [(0, 0, {
                'asset_id': self.id,
                'product_id': self.product_id.id or False,
                'name': self.name,
            })],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('New Asset %s') % mon_type.capitalize(),
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': order.id,
            'target': 'current',
        }

    def action_open_monetise_wizard(self):
        """Open the Monetize wizard to pick the transaction type."""
        self.ensure_one()
        if self.state != 'running':
            raise UserError(_("Only running assets can be monetised."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Monetise Asset'),
            'res_model': 'asset.monetise.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_asset_id': self.id},
        }
