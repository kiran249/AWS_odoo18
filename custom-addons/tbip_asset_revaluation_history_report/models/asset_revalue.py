# -*- coding: utf-8 -*-
from odoo import fields, models


class AssetRevalue(models.Model):
    _inherit = "asset.revalue"

    # Snapshot taken when the revaluation is applied to the asset, so the
    # history keeps the values of that moment (NBV / New NBV on the form are
    # computed live from the asset and change over time).
    prior_nbv = fields.Monetary(
        string="Prior Value (NBV)", readonly=True, copy=False,
        currency_field="currency_id")
    approved_nbv = fields.Monetary(
        string="New Value (NBV)", readonly=True, copy=False,
        currency_field="currency_id")
    change_amount = fields.Monetary(
        string="Change", readonly=True, copy=False,
        currency_field="currency_id")
    applied_by_id = fields.Many2one(
        "res.users", string="Approved By", readonly=True, copy=False)
    applied_on = fields.Datetime(string="Approved On", readonly=True, copy=False)

    def _apply_to_asset(self):
        self.ensure_one()
        prior = self.asset_id.net_book_value
        res = super()._apply_to_asset()
        self.asset_id.invalidate_recordset(["net_book_value"])
        new_value = self.asset_id.net_book_value
        self.sudo().write({
            "prior_nbv": prior,
            "approved_nbv": new_value,
            "change_amount": new_value - prior,
            "applied_by_id": self.env.user.id,
            "applied_on": fields.Datetime.now(),
        })
        return res