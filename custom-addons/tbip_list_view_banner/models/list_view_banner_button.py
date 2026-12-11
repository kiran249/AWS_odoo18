# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import json
from odoo.tools.safe_eval import safe_eval

class ListViewBannerButton(models.Model):
    _name = 'list.view.banner.button'
    _description = 'List View Banner Button'
    _order = 'sequence, id'

    banner_config_id = fields.Many2one(
        'list.view.banner.config', string='Banner Config',
        required=True, ondelete='cascade',
    )
    name = fields.Char(string='Button Label', required=True, translate=True)
    sequence = fields.Integer(string='Sequence', default=1)
    active = fields.Boolean(string='Active', default=True)

    # --- Icon ---
    icon_type = fields.Selection([
        ('fa', 'FontAwesome Icon'),
        ('text', 'Short Text / Abbreviation'),
    ], string='Icon Type', default='fa', required=True)
    icon_fa = fields.Char(string='FontAwesome Class', default='fa-cube')
    icon_text = fields.Char(string='Short Text')

    # --- Action ---
    action_type = fields.Selection([
        ('list', 'List / Tree View'),
        ('kanban', 'Kanban View'),
        ('form', 'Form View'),
        ('filter', 'Filter Current List'), 
    ], string='Action Type', default='list', required=True)
    linked_model_id = fields.Many2one(
        'ir.model', string='Linked Model', store=True, ondelete='cascade',
    )
    linked_model_name = fields.Char(
        related='linked_model_id.model', store=True, readonly=True,
    )
    window_action_id = fields.Many2one(
        'ir.actions.act_window', string='Window Action', ondelete='set null',
    )
    context = fields.Char(string='Extra Context', default='{}')
    domain = fields.Char(string='Filter Domain', default='[]')

    # --- Appearance ---
    button_color = fields.Char(string='Accent Color', default='#FFFFFF')
    button_bg = fields.Char(string='Button Background', default='rgba(255,255,255,0.18)')
    tooltip = fields.Char(string='Tooltip')
    group_ids = fields.Many2many('res.groups', string='Visible to Groups')

    model_id = fields.Many2one('ir.model', string='Model')
    definition_domain = fields.Char()
    model = fields.Char(related='linked_model_id.model', store=True, index=True, string='Models')
    is_record_count = fields.Boolean(string='Show Record Count', default=False)
    count_icon = fields.Char(
    string='Count Icon',
    help="FontAwesome class shown beside the record count, e.g. fa-file-text-o, fa-money, fa-list.",
    )

    # ── Amount total (Requirement 2) ─────────────────────────────────────
    # When 'show_amount_total' is on, 'amount_field_id' lists the fields of
    # the selected linked model; pick the price/amount field. The button
    # then shows the SUM of that field across all records matching
    # 'definition_domain' (like the record-count badge, but a money total).
    show_amount_total = fields.Boolean(
        string='Show Amount Total', default=False,
        help='Show the summed value of a chosen field across the matching '
             'records, right in the banner button (like the record count).',
    )
    amount_field_id = fields.Many2one(
        'ir.model.fields', string='Amount Field',
        ondelete='cascade',
        domain="[('model_id', '=', linked_model_id),"
               " ('ttype', 'in', ['monetary', 'float', 'integer'])]",
        help='Numeric / monetary field on the linked model to total up.',
    )
    amount_field_name = fields.Char(
        related='amount_field_id.name', store=True, readonly=True,
    )

    @api.onchange('linked_model_id')
    def _onchange_linked_model_clear_amount_field(self):
        # If the model changes, a field from the old model is invalid.
        if self.amount_field_id and self.amount_field_id.model_id != self.linked_model_id:
            self.amount_field_id = False

    def action_open_banner_line_form(self):
        self.ensure_one()
        if self.linked_model_id:
            self.sudo().write({'model': self.linked_model_id.model})
        return {
            'type': 'ir.actions.act_window',
            'name': 'Banner Button',
            'res_model': 'list.view.banner.button',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.constrains('action_type', 'linked_model_id')
    def _check_action_config(self):
        for rec in self:
            if not rec.linked_model_id:
                raise ValidationError(_(
                    'Button "%s": Please set a Linked Model.'
                ) % rec.name)

    def get_button_data_list(self):
        """Return list of button data dicts for frontend."""
        env_groups = self.env.user.groups_id.ids
        result = []
        for btn in self:
            if not btn.active:
                continue
            if btn.group_ids and not any(g in env_groups for g in btn.group_ids.ids):
                continue
            result.append(btn._get_button_data())
        return result

    def _get_button_data(self):
        self.ensure_one()

        action_info = {}
        record_count = 0
        all_approved = False
        pending_approval = False
        amount_total = 0.0
        currency_label = ''

        if self.linked_model_id and self.linked_model_name:
            try:
                raw_domain = self.definition_domain or '[]'
                domain = safe_eval(raw_domain)

                Model = self.env[self.linked_model_name].sudo()

                # ── Record count ──────────────────────────────────
                record_count = Model.search_count(domain) if self.is_record_count else 0

                action_info = {
                    'type': self.action_type,
                    'model': self.linked_model_name,
                    'domain': domain,
                    'context': self.context or '{}',
                }

                # ── Amount total ──────────────────────────────────
                if self.show_amount_total and self.amount_field_name:
                    records = Model.search(domain)
                    amount_total = (
                        sum(records.mapped(self.amount_field_name))
                        if records else 0.0
                    )
                    currency_label = self.env.company.currency_id.name or ''

                # ── Approval tick logic ───────────────────────────
                if record_count:
                    model_fields = Model.fields_get()
                    has_state = 'state' in model_fields
                    has_fy = (
                        'fiscal_year_id' in model_fields or
                        'from_fiscal_year_id' in model_fields
                    )

                    if domain:
                        # Domain given — check filtered records directly
                        if has_state:
                            records = Model.search(domain)
                            all_approved = all(
                                r.state in ['approved', 'confirm'] for r in records
                            )
                            pending_approval = (not all_approved) and any(
                                r.state in ['pending_approval', 'pending'] for r in records
                            )
                    else:
                        # No domain — apply FY filter
                        if has_state and has_fy:
                            banner_fy = self.banner_config_id.fiscal_year_id
                            records = Model.search([])
                            matched = records.filtered(
                                lambda r: (
                                    ('fiscal_year_id' in r._fields and
                                     r.fiscal_year_id.id == banner_fy.id) or
                                    ('from_fiscal_year_id' in r._fields and
                                     r.from_fiscal_year_id.id == banner_fy.id)
                                )
                            )
                            all_approved = bool(matched) and all(
                                r.state in ['approved', 'confirm'] for r in matched
                            )
                            pending_approval = (not all_approved) and bool(matched) and any(
                                r.state in ['pending_approval', 'pending'] for r in matched
                            )
                        elif has_state:
                            records = Model.search([])
                            all_approved = all(
                                r.state in ['approved', 'confirm'] for r in records
                            )
                            pending_approval = (not all_approved) and any(
                                r.state in ['pending_approval', 'pending'] for r in records
                            )

            except Exception:
                record_count = 0
                all_approved = False
                pending_approval = False
                amount_total = 0.0
                currency_label = ''

        return {
            'id': self.id,
            'name': self.name,
            'sequence': self.sequence,
            'icon_type': self.icon_type,
            'icon_fa': self.icon_fa or '',
            'icon_text': self.icon_text or '',
            'button_color': self.button_color or '#FFFFFF',
            'button_bg': self.button_bg or 'rgba(255,255,255,0.18)',
            'tooltip': self.tooltip or self.name,
            'model': self.linked_model_name,
            'record_count': record_count,
            'is_record_count': self.is_record_count,
            'count_icon': self.count_icon or '',
            'show_amount_total': bool(self.show_amount_total and self.amount_field_name),
            'amount_total': amount_total,
            'currency_label': currency_label,
            'all_approved': all_approved,
            'pending_approval': pending_approval,
            'action': action_info,
        }

    def unlink(self):
        banner_configs = self.mapped('banner_config_id')
        res = super().unlink()
        for banner in banner_configs:
            buttons = banner.button_ids.sorted('sequence')
            for idx, btn in enumerate(buttons, start=1):
                btn.write({'sequence': idx})
        return res