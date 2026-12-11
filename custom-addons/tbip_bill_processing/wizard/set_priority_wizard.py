# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import UserError


class SetPriorityWizard(models.TransientModel):
    _name = "set.priority.wizard"
    _description = "Set Priority Wizard"

    priority_type_id = fields.Many2one(
        "priority.type",
        string="Priority",
        required=True,
        help="Priority to apply to all selected Bill Processing records.",
    )

    def _user_can_set_priority(self, move):
        user = self.env.user
        if user.has_group('tbip_bill_processing.group_treasury_inspection_officer'):
            return True
        gmap = {
            'national_treasury': 'tbip_bill_processing.group_central_treasury',
            'provincial_treasury': 'tbip_bill_processing.group_provincial_treasury',
            'district_treasury': 'tbip_bill_processing.group_district_treasury',
            'self_processing': 'tbip_bill_processing.group_self_processing',
        }
        xmlid = gmap.get(move.treasury_type)
        return bool(xmlid) and user.has_group(xmlid)

    def action_apply(self):
        """Write the chosen priority to every selected account.move record."""
        self.ensure_one()

        active_ids = self.env.context.get("active_ids") or []
        moves = self.env["account.move"].browse(active_ids).exists()

        for move in moves:
            if not self._user_can_set_priority(move):
                raise UserError(_(
                    "You can set priority only on bills of your own treasury."))
            move.priority_type_id = self.priority_type_id

        return {"type": "ir.actions.act_window_close"}