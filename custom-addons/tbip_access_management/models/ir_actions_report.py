# -*- coding: utf-8 -*-
import logging
from odoo import models, api
from .base_model_extension import _tbip_table_exists

_logger = logging.getLogger(__name__)


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    @api.model
    def _tbip_hidden_report_ids(self, uid):
        """
        Return a set of ir.actions.report ids that should be hidden
        for the given uid, based on active tbip access rules.
        Looks up both direct user rules and group-based rules.
        """
        hidden = set()
        if uid == 1:
            return hidden

        if not _tbip_table_exists(self.env.cr, 'tbip_access_rule'):
            return hidden
        if not _tbip_table_exists(self.env.cr, 'tbip_access_rule_report'):
            return hidden

        # Groups the user belongs to
        self.env.cr.execute(
            "SELECT gid FROM res_groups_users_rel WHERE uid = %s", (uid,)
        )
        group_ids = [r[0] for r in self.env.cr.fetchall()] or [0]

        # Active rules matching this user (direct + via group)
        self.env.cr.execute(
            """
            SELECT DISTINCT r.id
            FROM tbip_access_rule r
            JOIN tbip_access_rule_user_rel rel ON rel.rule_id = r.id
            WHERE rel.user_id = %s AND r.active = TRUE
            UNION
            SELECT DISTINCT r.id
            FROM tbip_access_rule r
            JOIN tbip_access_rule_group_rel rel ON rel.rule_id = r.id
            WHERE rel.group_id = ANY(%s) AND r.active = TRUE
            """,
            (uid, group_ids)
        )
        rule_ids = [r[0] for r in self.env.cr.fetchall()]
        if not rule_ids:
            return hidden

        # Collect all report ids flagged for hiding
        self.env.cr.execute(
            "SELECT report_id FROM tbip_access_rule_report WHERE rule_id = ANY(%s)",
            (rule_ids,)
        )
        return {r[0] for r in self.env.cr.fetchall()}

    @api.model
    def get_bindings(self, model_name):
        """
        Filter out reports hidden by tbip access rules for the current user.
        Called by the web client to populate the Print section of the cog menu.
        """
        result = super().get_bindings(model_name)
        uid = self.env.uid
        hidden_ids = self._tbip_hidden_report_ids(uid)
        if hidden_ids and 'report' in result:
            result['report'] = [
                r for r in result['report']
                if r.get('id') not in hidden_ids
            ]
        return result
