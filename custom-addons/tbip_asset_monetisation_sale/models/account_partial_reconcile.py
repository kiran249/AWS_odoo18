import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        recs._check_asset_sales()
        return recs

    def _check_asset_sales(self):
        """A payment was reconciled: re-check the asset sales in progress of
        the customers involved. Never allowed to block the reconciliation."""
        partners = (self.debit_move_id | self.credit_move_id).partner_id
        if not partners:
            return
        try:
            with self.env.cr.savepoint():
                assets = self.env['asset.asset'].sudo().search([
                    ('encumbrance', '=', 'sale_in_progress'),
                    ('monetisation_order_id.partner_id', 'in', partners.ids),
                ])
                assets.mapped('monetisation_order_id').sudo()._check_sale_settled()
        except Exception as e:
            _logger.exception("Asset sale settlement check failed")
            for order in self.env['asset.asset'].sudo().search([
                    ('encumbrance', '=', 'sale_in_progress'),
                    ('monetisation_order_id.partner_id', 'in', partners.ids),
            ]).mapped('monetisation_order_id'):
                order.sudo().message_post(
                    body="Sold-status check failed: %s" % e)