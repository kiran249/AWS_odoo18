# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class StockAdjustmentLineJustificationWizard(models.TransientModel):
    _name = "stock.adjustment.line.justification.wizard"
    _description = "Stock Adjustment Line Justification Wizard"

    line_id = fields.Many2one(
        "stock.adjustment.request.line", required=True, ondelete="cascade"
    )
    justification = fields.Html(string="Justification")
    readonly_mode = fields.Boolean()

    def action_save(self):
        self.ensure_one()
        if self.line_id.request_id.state != "draft":
            raise UserError(_("Justification can only be edited in Draft state."))
        self.line_id.justification = self.justification
        return {"type": "ir.actions.act_window_close"}
