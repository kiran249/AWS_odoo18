from odoo import models, fields, api, _


class AssetAsset(models.Model):
    _inherit = 'asset.asset'

    dispose_ids = fields.One2many(
        'asset.dispose', 'asset_id', string='Disposals',
    )
    dispose_count = fields.Integer(compute='_compute_dispose_count')

    def _compute_dispose_count(self):
        data = {}
        if self.ids:
            groups = self.env['asset.dispose']._read_group(
                [('asset_id', 'in', self.ids), ('state', '=', 'approved')],
                ['asset_id'], ['__count'],
            )
            data = {asset.id: count for asset, count in groups}
        for rec in self:
            rec.dispose_count = data.get(rec.id, 0)

    def action_view_disposals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Disposals'),
            'res_model': 'asset.dispose',
            'view_mode': 'list,form',
            'domain': [('asset_id', '=', self.id),
                       ('state', '=', 'approved')],
            'context': {'default_asset_id': self.id},
        }
