# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class StockAdjustmentJustificationWizard(models.TransientModel):
    _name = "stock.adjustment.justification.wizard"
    _description = "Stock Adjustment Justification Wizard"

    move_id = fields.Many2one(
        "stock.move", required=True, ondelete="cascade"
    )
    justification = fields.Html(string="Justification")
    readonly_mode = fields.Boolean()

    def action_save(self):
        self.ensure_one()
        if self.move_id.picking_id.state != "draft":
            raise UserError(_("Justification can only be edited in Draft state."))
        self.move_id.justification = self.justification
        return {"type": "ir.actions.act_window_close"}
