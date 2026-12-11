from odoo import models, fields, api, _


class AssetAsset(models.Model):
    _inherit = 'asset.asset'

    revalue_ids = fields.One2many(
        'asset.revalue', 'asset_id', string='Revaluations',
    )
    revalue_count = fields.Integer(compute='_compute_revalue_count')

    def _compute_revalue_count(self):
        data = {}
        if self.ids:
            groups = self.env['asset.revalue']._read_group(
                [('asset_id', 'in', self.ids), ('state', '=', 'approved')],
                ['asset_id'], ['__count'],
            )
            data = {asset.id: count for asset, count in groups}
        for rec in self:
            rec.revalue_count = data.get(rec.id, 0)

    def action_view_revaluations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Revaluations'),
            'res_model': 'asset.revalue',
            'view_mode': 'list,form',
            'domain': [('asset_id', '=', self.id),
                       ('state', '=', 'approved')],
            'context': {'default_asset_id': self.id},
        }
