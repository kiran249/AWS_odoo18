# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import AccessDenied
import logging

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    tbip_rule_ids = fields.Many2many(
        'tbip.access.rule',
        'tbip_access_rule_user_rel',
        'user_id', 'rule_id',
        string='Access Rules',
    )

    # Same relation as tbip_rule_ids (tbip_access_rule_user_rel) — shown under
    # the user name on the form; first role is shown in the navbar.
    access_roles_id = fields.Many2many(
        related='tbip_rule_ids',
        readonly=False,
        string='Access Roles',
        help='Select the access roles for the user. '
             'When more than one is selected, the first is shown in the navbar.',
    )

    def _check_credentials(self, password, env):
        res = super()._check_credentials(password, env)
        # Guard: table may not exist during first install
        self.env.cr.execute(
            "SELECT 1 FROM pg_class WHERE relname = 'tbip_access_rule' LIMIT 1"
        )
        if not self.env.cr.fetchone():
            return res
        # Check disable_login via raw SQL to avoid ORM recursion
        self.env.cr.execute(
            """SELECT r.disable_login
               FROM tbip_access_rule r
               JOIN tbip_access_rule_user_rel rel ON rel.rule_id = r.id
               WHERE rel.user_id = %s AND r.active = TRUE
                 AND r.disable_login = TRUE
               LIMIT 1""",
            (self.id,)
        )
        if self.env.cr.fetchone():
            raise AccessDenied(
                "Your account has been disabled. "
                "Please contact the administrator."
            )
        return res

    @api.model
    def _get_tbip_flags(self):
        """Return combined access flags from all active rules for current user."""
        uid = self.env.uid
        flags = {
            'readonly_user': False,
            'disable_debug': False,
            'hide_import': False,
            'hide_export': False,
            'hide_duplicate': False,
            'hide_archive': False,
            'hide_create_m2o': False,
        }
        # Guard: table may not exist during first install
        self.env.cr.execute(
            "SELECT 1 FROM pg_class WHERE relname = 'tbip_access_rule' LIMIT 1"
        )
        if not self.env.cr.fetchone():
            return flags

        self.env.cr.execute(
            """SELECT r.read_only, r.disable_developer_mode,
                      r.hide_import, r.hide_export,
                      r.hide_duplicate, r.hide_archive,
                      r.hide_create_m2o
               FROM tbip_access_rule r
               JOIN tbip_access_rule_user_rel rel ON rel.rule_id = r.id
               WHERE rel.user_id = %s AND r.active = TRUE""",
            (uid,)
        )
        for row in self.env.cr.fetchall():
            if row[0]: flags['readonly_user'] = True
            if row[1]: flags['disable_debug'] = True
            if row[2]: flags['hide_import'] = True
            if row[3]: flags['hide_export'] = True
            if row[4]: flags['hide_duplicate'] = True
            if row[5]: flags['hide_archive'] = True
            if row[6]: flags['hide_create_m2o'] = True
        return flags
