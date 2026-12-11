from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """Inherited res.config.settings and added required fields"""
    _inherit = 'res.config.settings'

    margin_left_color = fields.Char(string="Margin Left Color",
                                    help='Margin-left color of mandatory field',
                                    config_parameter="tbip_ui_controls"
                                                     ".margin_left_color")
    margin_right_color = fields.Char(string="Margin Right Color",
                                     help='Margin-right color of mandatory '
                                          'field',
                                     config_parameter=
                                     "tbip_ui_controls"
                                     ".margin_right_color")
    margin_top_color = fields.Char(string="Margin Top Color",
                                   help='Margin-top color of mandatory field',
                                   config_parameter="tbip_ui_controls"
                                                    ".margin_top_color")
    margin_bottom_color = fields.Char(string="Margin Bottom Color",
                                      help='Margin-bottom color of mandatory '
                                           'field',
                                      config_parameter=
                                      "tbip_ui_controls"
                                      ".margin_bottom_color")
    field_background_color = fields.Char(string="Field Background Color",
                                         help='Background color of mandatory '
                                              'field',
                                         config_parameter=
                                         "tbip_ui_controls."
                                         "field_background_color")

    required_field_marker = fields.Char(
        string="Required Field Symbol",
        help='Notation symbol of mandatory '
             'fields',default='*',
        config_parameter="tbip_ui_controls.required_field_marker"
    )

    required_field_marker_color = fields.Char(
        string="Symbol Color",
        help='Color of mandatory '
             'field symbol',
        config_parameter=
        "tbip_ui_controls.required_field_marker_color"
    )
    o2m_bg_color = fields.Char(string="Background Color")
    o2m_border_color = fields.Char(string="Border Color")
    o2m_border_width = fields.Float(
        string="Border Width (px)",
        digits=(6, 2),   # allows values like 0.50
        default=0.5
    )
    o2m_text_color = fields.Char(string="Text Color")
    o2m_editable_only = fields.Boolean(
        string="Highlight Editable Fields Only",
        default=False,
        help="If enabled, the colors above are applied only to editable "
             "(non-readonly) cells in one2many tables. If disabled, the "
             "colors are applied to the entire one2many table, including "
             "readonly cells."
    )
    
    
    
    def action_reset_markers(self):
        params = self.env['ir.config_parameter'].sudo()

        keys = [
            'tbip_ui_controls.required_field_marker',
            'tbip_ui_controls.field_background_color',
            'tbip_ui_controls.margin_bottom_color',
            'tbip_ui_controls.margin_top_color',
            'tbip_ui_controls.margin_right_color',
            'tbip_ui_controls.margin_left_color',
            'tbip_ui_controls.required_field_marker_color'
        ]

        for key in keys:
            params.set_param(key,False)
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
    def action_reset_o2m_style(self):
        params = self.env['ir.config_parameter'].sudo()
    
        keys = [
            'tbip_ui_controls.o2m_bg_color',
            'tbip_ui_controls.o2m_border_color',
            'tbip_ui_controls.o2m_border_width',
            'tbip_ui_controls.o2m_text_color',
            'tbip_ui_controls.o2m_editable_only'
        ]
    
        # Reset the parameters to empty / default values
        for key in keys:
            params.set_param(key, False)  # or '' if you prefer string
    
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
    def set_values(self):
        res = super().set_values()
        params = self.env['ir.config_parameter'].sudo()

        # Mandatory Field Highlight
        params.set_param(
            'tbip_ui_controls.margin_left_color',
            self.margin_left_color or ''
        )
        params.set_param(
            'tbip_ui_controls.margin_right_color',
            self.margin_right_color or ''
        )
        params.set_param(
            'tbip_ui_controls.margin_top_color',
            self.margin_top_color or ''
        )
        params.set_param(
            'tbip_ui_controls.margin_bottom_color',
            self.margin_bottom_color or ''
        )
        params.set_param(
            'tbip_ui_controls.field_background_color',
            self.field_background_color or ''
        )
        params.set_param(
            'tbip_ui_controls.required_field_marker_color',
            self.required_field_marker_color or ''
        )

        # O2M Styling
        params.set_param(
            'tbip_ui_controls.o2m_bg_color',
            self.o2m_bg_color or ''
        )
        params.set_param(
            'tbip_ui_controls.o2m_border_color',
            self.o2m_border_color or ''
        )
        params.set_param(
            'tbip_ui_controls.o2m_border_width',
            self.o2m_border_width or 0.0
        )
        params.set_param(
            'tbip_ui_controls.o2m_text_color',
            self.o2m_text_color or ''
        )
        params.set_param(
            'tbip_ui_controls.o2m_editable_only',
            self.o2m_editable_only
        )

        return res

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()

        res.update({

            # Mandatory Field Highlight
            'margin_left_color': params.get_param(
                'tbip_ui_controls.margin_left_color', ''
            ),
            'margin_right_color': params.get_param(
                'tbip_ui_controls.margin_right_color', ''
            ),
            'margin_top_color': params.get_param(
                'tbip_ui_controls.margin_top_color', ''
            ),
            'margin_bottom_color': params.get_param(
                'tbip_ui_controls.margin_bottom_color', ''
            ),
            'field_background_color': params.get_param(
                'tbip_ui_controls.field_background_color', ''
            ),
            'required_field_marker_color': params.get_param(
                'tbip_ui_controls.required_field_marker_color', ''
            ),

            # O2M Styling
            'o2m_bg_color': params.get_param(
                'tbip_ui_controls.o2m_bg_color', ''
            ),
            'o2m_border_color': params.get_param(
                'tbip_ui_controls.o2m_border_color', ''
            ),
            'o2m_border_width': float(params.get_param(
                'tbip_ui_controls.o2m_border_width', 0.0
            )),
            'o2m_text_color': params.get_param(
                'tbip_ui_controls.o2m_text_color', ''
            ),
            'o2m_editable_only': params.get_param(
                'tbip_ui_controls.o2m_editable_only', False
            ) in (True, 'True', 'true', '1', 1),
        })

        return res