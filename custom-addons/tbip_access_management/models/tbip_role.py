# -*- coding: utf-8 -*-
from odoo import models, fields, api, Command
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class TbipRole(models.Model):
    """
    A named Role that bundles:
      - users who belong to it
      - Odoo permission groups applied to those users when the role is assigned

    Roles can also be attached to tbip.access.rule records so that all rules
    apply to every user in the role without listing users one by one.
    """
    _name = 'tbip.role'
    _description = 'Access Role'
    _order = 'name'

    name = fields.Char(string='Role Name', required=True)
    active = fields.Boolean(default=True)

    user_ids = fields.Many2many(
        'res.users',
        'tbip_role_user_rel',
        'role_id', 'user_id',
        string='Users',
    )

    groups_ids = fields.Many2many(
        'res.groups',
        'tbip_role_group_rel',
        'role_id', 'group_id',
        string='Permission Groups',
        help='Odoo groups automatically applied to users when this role is assigned.',
    )

    notes = fields.Text(string='Notes')

    # ── Smart button counts ───────────────────────────────────────────────
    user_count = fields.Integer(compute='_compute_counts')
    groups_count = fields.Integer(compute='_compute_counts')
    accesses_count = fields.Integer(compute='_compute_counts')
    rules_count = fields.Integer(compute='_compute_counts')

    @api.depends('user_ids', 'groups_ids')
    def _compute_counts(self):
        for rec in self:
            rec.user_count = len(rec.user_ids)
            rec.groups_count = len(rec.groups_ids)
            rec.accesses_count = len(rec.groups_ids.model_access)
            rec.rules_count = len(rec.groups_ids.rule_groups)

    # ── Smart button actions ──────────────────────────────────────────────
    def action_get_groups(self):
        self.ensure_one()
        return {
            'name': 'Permission Groups',
            'view_mode': 'list,form',
            'res_model': 'res.groups',
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False},
            'domain': [('id', 'in', self.groups_ids.ids)],
        }

    def action_get_accesses(self):
        self.ensure_one()
        return {
            'name': 'Access Rights',
            'view_mode': 'list,form',
            'res_model': 'ir.model.access',
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False},
            'domain': [('id', 'in', self.groups_ids.model_access.ids)],
        }

    def action_get_rules(self):
        self.ensure_one()
        return {
            'name': 'Record Rules',
            'view_mode': 'list,form',
            'res_model': 'ir.rule',
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False},
            'domain': [('id', 'in', self.groups_ids.rule_groups.ids)],
        }

    # ── Group sync when role groups change ───────────────────────────────
    def write(self, vals):
        result = super().write(vals)
        if 'groups_ids' in vals:
            self._sync_user_groups()
        return result

    def _sync_user_groups(self):
        """Push this role's permission groups onto every user in the role."""
        for role in self:
            if role.user_ids:
                role.user_ids.sudo().write({
                    'groups_id': [Command.set(role.groups_ids.ids)]
                })
