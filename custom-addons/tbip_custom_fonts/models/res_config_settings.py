# -*- coding: utf-8 -*-
from odoo import fields, models

_FALLBACK_PARAM = 'tbip_custom_fonts.backend_fallback_font_ids'


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tbip_backend_font_id = fields.Many2one(
        'tbip.custom.font',
        string='Primary Backend Font',
        config_parameter='tbip_custom_fonts.backend_font_id',
        help='Primary font applied across the Odoo backend. This is the '
             'first font in the CSS font-family stack, used for any '
             'character it covers.',
    )
    tbip_backend_fallback_font_ids = fields.Many2many(
        'tbip.custom.font',
        'tbip_custom_fonts_settings_fallback_rel',
        'settings_id', 'font_id',
        string='Fallback Fonts',
        help='Additional fonts appended after the primary in the font-family '
             'stack. Combined with a per-font Unicode Range, this handles '
             'per-script fallbacks: e.g. set Phetsarath OT (with '
             'unicode-range U+0E80-0EFF) as a fallback so Lao characters '
             'render correctly no matter what the primary font is.',
    )

    # Many2many can't use config_parameter=. Serialize IDs to a plain
    # ir.config_parameter string so the choice survives across sessions.
    def get_values(self):
        res = super().get_values()
        raw = self.env['ir.config_parameter'].sudo().get_param(
            _FALLBACK_PARAM, '')
        ids = [int(i) for i in raw.split(',') if i.strip().isdigit()]
        res['tbip_backend_fallback_font_ids'] = [(6, 0, ids)]
        return res

    def set_values(self):
        super().set_values()
        ids = self.tbip_backend_fallback_font_ids.ids
        self.env['ir.config_parameter'].sudo().set_param(
            _FALLBACK_PARAM, ','.join(str(i) for i in ids))
