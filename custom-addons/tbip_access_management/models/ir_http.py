# -*- coding: utf-8 -*-
import logging
from odoo import models, api
from .base_model_extension import _tbip_table_exists

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        res = super().session_info()
        uid = self.env.uid
        # Navbar role label — set before any early return below.
        res['tbip_access_role'] = self._tbip_get_navbar_role()
        if uid == 1:
            res['tbip_access_restrictions'] = None
            return res

        if not _tbip_table_exists(self.env.cr, 'tbip_access_rule'):
            res['tbip_access_restrictions'] = None
            return res

        # Get user group ids
        self.env.cr.execute(
            "SELECT gid FROM res_groups_users_rel WHERE uid = %s", (uid,)
        )
        group_ids = [r[0] for r in self.env.cr.fetchall()] or [0]

        # Active rules for this user (direct + via group)
        self.env.cr.execute(
            """SELECT DISTINCT r.id FROM tbip_access_rule r
               JOIN tbip_access_rule_user_rel rel ON rel.rule_id = r.id
               WHERE rel.user_id = %s AND r.active = TRUE
               UNION
               SELECT DISTINCT r.id FROM tbip_access_rule r
               JOIN tbip_access_rule_group_rel rel ON rel.rule_id = r.id
               WHERE rel.group_id = ANY(%s) AND r.active = TRUE""",
            (uid, group_ids)
        )
        rule_ids = [r[0] for r in self.env.cr.fetchall()]
        if not rule_ids:
            res['tbip_access_restrictions'] = None
            return res

        # Global flags from rules
        self.env.cr.execute(
            """SELECT
                bool_or(read_only),
                bool_or(disable_developer_mode),
                bool_or(hide_chatter),
                bool_or(hide_import),
                bool_or(hide_export),
                bool_or(hide_archive),
                bool_or(hide_duplicate),
                bool_or(hide_create_m2o),
                bool_or(hide_send_message),
                bool_or(hide_log_note),
                bool_or(hide_activities)
               FROM tbip_access_rule
               WHERE id = ANY(%s)""",
            (rule_ids,)
        )
        row = self.env.cr.fetchone() or [False] * 11
        is_readonly      = bool(row[0])
        is_debug         = bool(row[1])
        is_chatter       = bool(row[2])
        hide_import      = bool(row[3])
        hide_export      = bool(row[4])
        hide_archive     = bool(row[5])
        hide_duplicate   = bool(row[6])
        hide_create_m2o  = bool(row[7])
        hide_send_message = bool(row[8])
        hide_log_note    = bool(row[9])
        hide_activities  = bool(row[10])

        # Model-level restrictions
        models_data = {}
        if _tbip_table_exists(self.env.cr, 'tbip_access_rule_model'):
            # Check that new columns exist (added in v3 — not present before -u)
            self.env.cr.execute(
                """SELECT 1 FROM information_schema.columns
                   WHERE table_name = 'tbip_access_rule_model'
                     AND column_name = 'model_readonly' LIMIT 1"""
            )
            has_new_cols = bool(self.env.cr.fetchone())
            if has_new_cols:
                self.env.cr.execute(
                    """SELECT
                        ml.model_id,
                        im.model,
                        bool_or(ml.model_readonly),
                        bool_or(ml.hide_create),
                        bool_or(ml.hide_delete),
                        bool_or(ml.hide_duplicate_model),
                        bool_or(ml.hide_archive_model),
                        bool_or(ml.hide_export_model),
                        bool_or(ml.hide_import_model),
                        bool_or(ml.hide_chatter_model)
                       FROM tbip_access_rule_model ml
                       JOIN ir_model im ON im.id = ml.model_id
                       WHERE ml.rule_id = ANY(%s)
                       GROUP BY ml.model_id, im.model""",
                    (rule_ids,)
                )
                for r in self.env.cr.fetchall():
                    models_data[r[1]] = {
                        'model':             r[1],
                        'is_model_readonly': bool(r[2]),
                        'is_hide_create':    bool(r[3]),
                        'is_hide_delete':    bool(r[4]),
                        'is_hide_duplicate': bool(r[5]),
                        'is_hide_archive':   bool(r[6]),
                        'is_hide_export':    bool(r[7]),
                        'is_hide_import':    bool(r[8]),
                        'is_hide_chatter':   bool(r[9]),
                        'report_ids':        [],
                        'action_ids':        [],
                    }

        # Model-level report hide ids
        if _tbip_table_exists(self.env.cr, 'tbip_access_rule_report'):
            self.env.cr.execute(
                """SELECT im.model, array_agg(rr.report_id)
                   FROM tbip_access_rule_report rr
                   JOIN ir_model im ON im.id = rr.model_id
                   WHERE rr.rule_id = ANY(%s)
                   GROUP BY im.model""",
                (rule_ids,)
            )
            for model_name, report_ids in self.env.cr.fetchall():
                if model_name not in models_data:
                    models_data[model_name] = {
                        'model': model_name,
                        'is_model_readonly': False,
                        'is_hide_create': False,
                        'is_hide_delete': False,
                        'is_hide_duplicate': False,
                        'is_hide_archive': False,
                        'is_hide_export': False,
                        'is_hide_import': False,
                        'is_hide_chatter': False,
                        'report_ids': [],
                        'action_ids': [],
                    }
                models_data[model_name]['report_ids'] = [
                    i for i in report_ids if i
                ]

        res['tbip_access_restrictions'] = {
            'is_debug':           is_debug,
            'is_chatter':         is_chatter,
            'is_readonly':        is_readonly,
            'hide_import':        hide_import,
            'hide_export':        hide_export,
            'hide_archive':       hide_archive,
            'hide_duplicate':     hide_duplicate,
            'hide_create_m2o':    hide_create_m2o,
            'hide_send_message':  hide_send_message,
            'hide_log_note':      hide_log_note,
            'hide_activities':    hide_activities,
            'models':             list(models_data.values()),
        }
        return res

    def _tbip_get_navbar_role(self):
        """First Access Role of the current user (+ all names for tooltip)."""
        if not self.env.uid or not _tbip_table_exists(self.env.cr, 'tbip_access_rule'):
            return False
        # sudo: plain users may not read tbip.access.rule. Archived rules are
        # excluded; order follows tbip.access.rule _order (same as the tags).
        roles = self.env.user.sudo().tbip_rule_ids
        if not roles:
            return False
        return {
            'id': roles[0].id,
            'name': roles[0].name,
            'all_names': roles.mapped('name'),
        }
