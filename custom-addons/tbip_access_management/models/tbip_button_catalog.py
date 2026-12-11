# -*- coding: utf-8 -*-
"""
Button Catalog
==============
Auto-populated cache of buttons defined in a model's views.
Used to power the dropdown on tbip.access.rule.button lines so the user
picks a real button instead of typing the technical name.
"""
import logging
from lxml import etree
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class TbipButtonCatalog(models.Model):
    _name = 'tbip.button.catalog'
    _description = 'Button Catalog (auto-populated from views)'
    _order = 'model_id, string, name'
    _rec_name = 'display_name'

    model_id = fields.Many2one(
        'ir.model', string='Model', required=True,
        ondelete='cascade', index=True,
    )
    name = fields.Char(
        string='Technical Name', required=True,
        help='Value of the "name" attribute on the <button> element.',
    )
    string = fields.Char(
        string='Label',
        help='Value of the "string" attribute (visible label).',
    )
    view_type = fields.Char(string='View Type')
    display_name = fields.Char(
        compute='_compute_display_name', store=True, index=True,
    )

    _sql_constraints = [
        ('unique_button_per_model',
         'unique(model_id, name)',
         'A button with this technical name already exists for the model.'),
    ]

    @api.depends('name', 'string')
    def _compute_display_name(self):
        for rec in self:
            if rec.string and rec.name:
                rec.display_name = f"{rec.string} ({rec.name})"
            elif rec.name:
                rec.display_name = rec.name
            else:
                rec.display_name = rec.string or '(unnamed)'

    # ─────────────────────────────────────────────────────────────────────
    # Scanner
    # ─────────────────────────────────────────────────────────────────────
    @api.model
    def _rescan_model(self, model_id):
        """
        Parse form/list/kanban views for the given ir.model.id, extract
        <button name="..."> nodes, and upsert them into the catalog.
        Called on onchange of model_id in the rule form so the dropdown
        stays fresh without needing a cron job.
        """
        if not model_id:
            return
        model = self.env['ir.model'].sudo().browse(int(model_id))
        if not model.exists() or not model.model:
            return

        views = self.env['ir.ui.view'].sudo().search([
            ('model', '=', model.model),
            ('type', 'in', ('form', 'list', 'tree', 'kanban')),
        ])

        found = {}   # {name: (string, view_type)}
        for view in views:
            arch_str = view.arch or view.arch_db
            if not arch_str:
                continue
            try:
                arch = etree.fromstring(arch_str)
            except Exception as e:
                _logger.debug(
                    'tbip.button.catalog: skip view %s (%s)', view.id, e
                )
                continue
            for btn in arch.xpath('//button[@name]'):
                bname = (btn.get('name') or '').strip()
                # Skip action-id references like "%(module.action_x)d"
                if not bname or bname.startswith('%('):
                    continue
                bstring = (btn.get('string') or '').strip()
                # Keep the entry that has a non-empty string label
                if bname not in found or (
                    bstring and not found[bname][0]
                ):
                    found[bname] = (bstring, view.type)

        # Upsert
        existing = {
            r.name: r for r in self.sudo().search(
                [('model_id', '=', model.id)]
            )
        }
        for name, (string, vtype) in found.items():
            if name in existing:
                rec = existing[name]
                if rec.string != string or rec.view_type != vtype:
                    rec.write({'string': string, 'view_type': vtype})
            else:
                self.sudo().create({
                    'model_id': model.id,
                    'name': name,
                    'string': string,
                    'view_type': vtype,
                })

        # Drop stale entries (button removed from views)
        stale = set(existing.keys()) - set(found.keys())
        if stale:
            self.sudo().search([
                ('model_id', '=', model.id),
                ('name', 'in', list(stale)),
            ]).unlink()
