# -*- coding: utf-8 -*-
from odoo import models, api
import logging

_logger = logging.getLogger(__name__)


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _visible_menu_ids(self, debug=False):
        visible = super()._visible_menu_ids(debug=debug)
        uid = self.env.uid
        if uid == 1:
            return visible

        # Guard: table may not exist during first install
        self.env.cr.execute(
            "SELECT 1 FROM pg_class WHERE relname = 'tbip_access_rule' LIMIT 1"
        )
        if not self.env.cr.fetchone():
            return visible

        self.env.cr.execute(
            "SELECT company_id FROM res_users WHERE id = %s", (uid,)
        )
        row = self.env.cr.fetchone()
        company_id = row[0] if row else False

        # Get user's group ids
        self.env.cr.execute(
            "SELECT gid FROM res_groups_users_rel WHERE uid = %s", (uid,)
        )
        user_group_ids = [r[0] for r in self.env.cr.fetchall()] or [0]

        # Get all active rules for this user (direct + via group)
        self.env.cr.execute(
            """SELECT DISTINCT r.id FROM tbip_access_rule r
               JOIN tbip_access_rule_user_rel rel ON rel.rule_id = r.id
               WHERE rel.user_id = %s AND r.active = TRUE
               UNION
               SELECT DISTINCT r.id FROM tbip_access_rule r
               JOIN tbip_access_rule_group_rel rel ON rel.rule_id = r.id
               WHERE rel.group_id = ANY(%s) AND r.active = TRUE""",
            (uid, user_group_ids)
        )
        rule_ids = [r[0] for r in self.env.cr.fetchall()]
        if not rule_ids:
            return visible

        rules = self.env['tbip.access.rule'].sudo().browse(rule_ids)
        hidden = set()
        for rule in rules:
            if rule.company_ids and company_id not in rule.company_ids.ids:
                continue
            for line in rule.menu_line_ids:
                hidden.add(line.menu_id.id)

        return visible - hidden