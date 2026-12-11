from odoo import api, models, registry


class IrUiMenu(models.Model):
    """Extend ir.ui.menu to apply role-based UI restrictions."""
    _inherit = 'ir.ui.menu'

    @api.model
    def _visible_menu_ids(self, debug=False):
        """Hide menus configured to be hidden for the user's role."""
        visible_menu_ids = super()._visible_menu_ids(debug=debug)
        role = self.env.user.access_role_id
        if not role.role_management_id or not role.role_management_id.menu_ids:
            return visible_menu_ids
        hidden_menu_ids = set(role.role_management_id.menu_ids.ids)
        return visible_menu_ids - hidden_menu_ids

