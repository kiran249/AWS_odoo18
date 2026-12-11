from odoo import models

O2M_ENHANCED_GROUP = 'tbip_web_o2m_enhanced.group_o2m_enhanced_user'
O2M_EDIT_STATES_PARAM = 'tbip_web_o2m_enhanced.edit_states'


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        """Tell the web client whether the current user may use the toolbar.

        Read synchronously by auto_enhance.js at page load: users outside the
        group get Odoo's plain one2many widgets, untouched.
        """
        info = super().session_info()
        info['o2m_enhanced_allowed'] = self.env.user.has_group(O2M_ENHANCED_GROUP)
        # States of the parent record in which the editing tools (import,
        # paste, bulk edit, duplicate, delete) are available
        # (system parameter, comma-separated). None = no restriction.
        states = self.env['ir.config_parameter'].sudo().get_param(O2M_EDIT_STATES_PARAM, '')
        states = [state.strip() for state in states.split(',') if state.strip()]
        info['o2m_edit_states'] = states or None
        return info