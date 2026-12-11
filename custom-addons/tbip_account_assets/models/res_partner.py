# -*- encoding: utf-8 -*-
##############################################################################
#
# ERP Heritage
# Copyright (C) 2026 (https://www.erpheritage.com.au/)
#
##############################################################################
"""
res.partner extension: linked-asset counter.

Surfaces a stat-button on the partner form for vendors:

  * "Assets supplied" - count of fixed assets where this partner is
    the vendor (asset.asset.partner_id).

The button hides when the count is zero so a regular customer's
partner form stays clean.
"""

from odoo import api, fields, models
from odoo.addons.tbip_account_base.tools.orm_compat import read_group_compat


class ResPartner(models.Model):
    _inherit = 'res.partner'

    eh_asset_count = fields.Integer(
        compute='_compute_eh_asset_count',
        help="Fixed assets supplied by this partner (vendor link).",
    )

    @api.depends_context('uid')
    def _compute_eh_asset_count(self):
        Asset = self.env['asset.asset'].sudo()
        groups = read_group_compat(Asset,
            [('partner_id', 'in', self.ids), ('state', '!=', 'disposed')],
            groupby=['partner_id'],
            aggregates=['__count'],
        )
        counts = {p.id: c for p, c in groups}
        for partner in self:
            partner.eh_asset_count = counts.get(partner.id, 0)

    def action_view_eh_assets(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Assets supplied',
            'res_model': 'asset.asset',
            'view_mode': 'kanban,list,form',
            'views': [(False, 'kanban'), (False, 'list'), (False, 'form')],
            'domain': [('partner_id', '=', self.id)],
        }
