# -*- coding: utf-8 -*-
from odoo import models, fields, api


class BillType(models.Model):
    _inherit = 'bill.type'

    priority = fields.Char(
        string="Priority",
        help="Priority label shown on bill cards (e.g. Urgent, P1, P2).",translate=True
    )


class PriorityType(models.Model):
    _name = "priority.type"
    _description = "Priority Type"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _visible_menu_ids(self, debug=False):
        menu_ids = super()._visible_menu_ids(debug=debug)
        user = self.env.user
        if (
            not user.has_group('base.group_system')
            and (
                user.has_group('tbip_bill_processing.group_central_treasury')
                or user.has_group('tbip_bill_processing.group_district_treasury')
                or user.has_group('tbip_bill_processing.group_provincial_treasury')
                or user.has_group('tbip_bill_processing.group_self_processing')
            )
        ):
            bills_menu = self.env.ref(
                'account.menu_action_move_in_invoice_type',
                raise_if_not_found=False,
            )
            if bills_menu:
                menu_ids -= {bills_menu.id}
        return menu_ids    