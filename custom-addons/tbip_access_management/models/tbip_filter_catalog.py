# -*- coding: utf-8 -*-
"""
Filter & Group-By Catalog
=========================
Auto-populated cache of <filter> elements defined in a model's search views.
Powers the dropdown on tbip.access.rule.filter lines so the user picks
a real filter/group-by instead of typing the technical name attribute.
"""
import logging
from lxml import etree
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class TbipFilterCatalog(models.Model):
    _name = 'tbip.filter.catalog'
    _description = 'Filter/GroupBy Catalog (auto-populated from search views)'
    _order = 'model_id, filter_type, string, name'
    _rec_name = 'display_name'

    model_id = fields.Many2one(
        'ir.model', string='Model', required=True,
        ondelete='cascade', index=True,
    )
    name = fields.Char(
        string='Technical Name', required=True,
        help='Value of the "name" attribute on the <filter> element.',
    )
    string = fields.Char(
        string='Label',
        help='Value of the "string" attribute (visible label).',
    )
    filter_type = fields.Selection([
        ('filter', 'Filter'),
        ('groupby', 'Group By'),
    ], string='Type', required=True, default='filter')
    display_name = fields.Char(
        compute='_compute_display_name', store=True, index=True,
    )

    _sql_constraints = [
        ('unique_filter_per_model',
         'unique(model_id, name, filter_type)',
         'A filter/groupby with this name already exists for the model.'),
    ]

    @api.depends('name', 'string', 'filter_type')
    def _compute_display_name(self):
        for rec in self:
            label = rec.string or rec.name or '(unnamed)'
            type_label = 'Group By' if rec.filter_type == 'groupby' else 'Filter'
            rec.display_name = f"{label} [{type_label}] ({rec.name})"

    # ─────────────────────────────────────────────────────────────────────
    # Scanner
    # ─────────────────────────────────────────────────────────────────────
    @api.model
    def _rescan_model(self, model_id):
        """
        Parse search views for the given ir.model.id, extract
        <filter name="..."> nodes, and upsert them into the catalog.
        Called on onchange of model_id in the rule form.
        """
        if not model_id:
            return
        model = self.env['ir.model'].sudo().browse(int(model_id))
        if not model.exists() or not model.model:
            return

        views = self.env['ir.ui.view'].sudo().search([
            ('model', '=', model.model),
            ('type', '=', 'search'),
        ])

        found = {}  # {(name, filter_type): string}
        for view in views:
            arch_str = view.arch or view.arch_db
            if not arch_str:
                continue
            try:
                arch = etree.fromstring(arch_str)
            except Exception as e:
                _logger.debug(
                    'tbip.filter.catalog: skip view %s (%s)', view.id, e
                )
                continue

            for f in arch.xpath('//filter[@name]'):
                fname = (f.get('name') or '').strip()
                if not fname:
                    continue
                fstring = (f.get('string') or '').strip()
                # Detect group-by: has 'context' with group_by key
                context_str = f.get('context', '')
                is_groupby = 'group_by' in context_str
                ftype = 'groupby' if is_groupby else 'filter'
                key = (fname, ftype)
                if key not in found or (fstring and not found[key]):
                    found[key] = fstring

        # Upsert
        existing = {
            (r.name, r.filter_type): r
            for r in self.sudo().search([('model_id', '=', model.id)])
        }
        for (name, ftype), fstring in found.items():
            if (name, ftype) in existing:
                rec = existing[(name, ftype)]
                if rec.string != fstring:
                    rec.write({'string': fstring})
            else:
                self.sudo().create({
                    'model_id': model.id,
                    'name': name,
                    'string': fstring,
                    'filter_type': ftype,
                })

        # Drop stale entries
        stale_keys = set(existing.keys()) - set(found.keys())
        if stale_keys:
            stale_names = [k[0] for k in stale_keys]
            stale_types = [k[1] for k in stale_keys]
            for key in stale_keys:
                self.sudo().search([
                    ('model_id', '=', model.id),
                    ('name', '=', key[0]),
                    ('filter_type', '=', key[1]),
                ]).unlink()
