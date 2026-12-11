# -*- coding: utf-8 -*-
from odoo import models, fields


class ListViewBannerModelLine(models.Model):
    _name = 'list.view.banner.model.line'
    _description = 'Banner Model Domain Line'
    _order = 'id'

    banner_config_id = fields.Many2one(
        'list.view.banner.config', required=True, ondelete='cascade',
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True,
        ondelete='cascade', domain=[('transient', '=', False)],
    )
    model_name = fields.Char(
        related='model_id.model', store=True, readonly=True,
    )
    visibility_domain = fields.Char(
        string='Visibility Domain', default='[]',
        help=(
            'Restrict which view of this model shows the banner.\n'
            'Evaluated against the action context.\n\n'
            'Examples (for account.move):\n'
            '  [("move_type","=","in_invoice")]  → Vendor Bills only\n'
            '  []  → show on all views of this model'
        ),
    )

    def action_open_domain_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Edit Domain Rule',
            'res_model': 'list.view.banner.model.line',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }