from odoo import api, fields, models, _
from odoo.exceptions import UserError


class MetabaseDashboard(models.Model):
    _name = 'metabase.dashboard'
    _description = 'Metabase Dashboard'
    _rec_name = 'name'
    _order = 'name'

    config_id = fields.Many2one(
        'metabase.config',
        string='Configuration',
        required=True,
        ondelete='cascade',
    )
    name = fields.Char(string='Metabase Dashboard Name', required=True)
    metabase_id = fields.Integer(string='Metabase Internal ID')
    public_uuid = fields.Char(string='Metabase Dashboard Public UUID')

    # Menu integration fields
    menu_ids = fields.One2many(
        'metabase.dashboard.menu',
        'dashboard_id',
        string='Menus',
    )

    def action_open_dashboard(self):
        self.ensure_one()
        if not self.public_uuid:
            raise UserError(_(
                'This dashboard has no public UUID. '
                'Enable public sharing in Metabase for this dashboard.'
            ))
        embed_url = '%s/public/dashboard/%s' % (
            self.config_id.metabase_url.rstrip('/'),
            self.public_uuid,
        )
        return {
            'type': 'ir.actions.act_url',
            'url': embed_url,
            'target': 'new',
        }

    def action_open_embedded(self):
        """Open dashboard embedded in Odoo via client action."""
        self.ensure_one()
        if not self.public_uuid:
            raise UserError(_(
                'This dashboard has no public UUID. '
                'Enable public sharing in Metabase for this dashboard.'
            ))
        embed_url = '%s/public/dashboard/%s' % (
            self.config_id.metabase_url.rstrip('/'),
            self.public_uuid,
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'metabase_dashboard_view',
            'name': self.name,
            'params': {
                'url': embed_url,
                'dashboard_name': self.name,
            },
        }


class MetabaseDashboardMenu(models.Model):
    """Links a Metabase dashboard to an Odoo parent menu with sequence and access groups."""
    _name = 'metabase.dashboard.menu'
    _description = 'Metabase Dashboard Menu'
    _rec_name = 'name'

    dashboard_id = fields.Many2one(
        'metabase.dashboard',
        string='Dashboard',
        required=True,
        ondelete='cascade',
    )
    name = fields.Char(string='Name', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    parent_menu_id = fields.Many2one(
        'ir.ui.menu',
        string='Parent Menu',
    )
    group_ids = fields.Many2many(
        'res.groups',
        string='Access Groups',
    )
    menu_id = fields.Many2one(
        'ir.ui.menu',
        string='Generated Menu',
        readonly=True,
        copy=False,
    )
    action_id = fields.Many2one(
        'ir.actions.client',
        string='Generated Action',
        readonly=True,
        copy=False,
    )

    def _get_embed_url(self):
        dashboard = self.dashboard_id
        return '%s/public/dashboard/%s' % (
            dashboard.config_id.metabase_url.rstrip('/'),
            dashboard.public_uuid,
        )

    def _create_or_update_action(self):
        self.ensure_one()
        embed_url = self._get_embed_url()
        vals = {
            'name': self.name,
            'tag': 'metabase_dashboard_view',
            'params': {
                'url': embed_url,
                'dashboard_name': self.dashboard_id.name,
            },
        }
        if self.action_id:
            self.action_id.write(vals)
            return self.action_id
        else:
            action = self.env['ir.actions.client'].create(vals)
            self.action_id = action
            return action

    def _create_or_update_menu(self, action):
        self.ensure_one()
        vals = {
            'name': self.name,
            'sequence': self.sequence,
            'parent_id': self.parent_menu_id.id if self.parent_menu_id else False,
            'action': 'ir.actions.client,%d' % action.id,
            'groups_id': [(6, 0, self.group_ids.ids)],
        }
        if self.menu_id:
            self.menu_id.write(vals)
        else:
            menu = self.env['ir.ui.menu'].create(vals)
            self.menu_id = menu

    def action_generate_menu(self):
        for rec in self:
            if not rec.dashboard_id.public_uuid:
                raise UserError(_(
                    'Dashboard "%s" has no public UUID. '
                    'Enable public sharing in Metabase first.'
                ) % rec.dashboard_id.name)
            action = rec._create_or_update_action()
            rec._create_or_update_menu(action)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Menus generated'),
                'message': _('Menu items have been created/updated successfully.'),
                'type': 'success',
                'sticky': False,
            },
        }

    def _cleanup_generated(self):
        """Delete generated menu and action for these records."""
        menus = self.mapped('menu_id')
        actions = self.mapped('action_id')
        if menus:
            menus.unlink()
        if actions:
            actions.unlink()

    def unlink(self):
        self._cleanup_generated()
        return super().unlink()

    def write(self, vals):
        # If key fields change, remove old generated menu/action so they don't become orphans
        trigger_fields = {'name', 'parent_menu_id', 'group_ids', 'sequence', 'dashboard_id'}
        if trigger_fields & set(vals.keys()):
            self._cleanup_generated()
        return super().write(vals)

    def action_remove_menu(self):
        self._cleanup_generated()
