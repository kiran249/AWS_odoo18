import time
import logging

import jwt
import requests as req

from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

_logger = logging.getLogger(__name__)


class MetabaseDashboard(models.Model):
    _name = 'metabase.dashboard'
    _description = 'Metabase Dashboard'
    _order = 'sequence, id'

    name = fields.Char(
        string='Dashboard Name',
        required=True,
        help='Display name shown in the menu.',
    )
    metabase_dashboard_id = fields.Integer(
        string='Metabase Dashboard ID',
        required=True,
        help='The numeric ID of the dashboard in Metabase. '
             'Find it in the Metabase URL: /dashboard/42 means ID = 42. '
             'Or use "Sync from Metabase" in Settings to auto-populate.',
    )
    group_ids = fields.Many2many(
        'res.groups',
        'metabase_api_dashboard_group_rel',
        'dashboard_id',
        'group_id',
        string='Allowed Groups',
        help='User groups that can see this dashboard. Leave empty for all users.',
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10,
        help='Order in the menu. Lower number = higher position.',
    )
    active = fields.Boolean(
        string='Active',
        default=True,
        help='Uncheck to hide this dashboard without deleting it.',
    )
    description = fields.Text(
        string='Description',
        help='Optional notes about this dashboard.',
    )
    enable_embedding = fields.Boolean(
        string='Embedding Enabled in Metabase',
        default=False,
        help='Whether this dashboard has been published for embedding in Metabase. '
             'Enable via Metabase: Dashboard > Share > Embed > Publish.',
    )

    @api.constrains('metabase_dashboard_id')
    def _check_metabase_dashboard_id(self):
        for record in self:
            if record.metabase_dashboard_id and record.metabase_dashboard_id <= 0:
                raise ValidationError('Metabase Dashboard ID must be a positive integer.')

    _sql_constraints = [
        ('unique_metabase_dashboard_id', 'UNIQUE(metabase_dashboard_id)',
         'A dashboard with this Metabase Dashboard ID already exists.'),
    ]

    def _get_metabase_config(self):
        """Retrieve Metabase configuration from system parameters."""
        ICP = self.env['ir.config_parameter'].sudo()
        return {
            'site_url': ICP.get_param('tbip_metabase_api.metabase_site_url', ''),
            'api_key': ICP.get_param('tbip_metabase_api.metabase_api_key', ''),
            'secret_key': ICP.get_param('tbip_metabase_api.metabase_secret_key', ''),
            'token_expiry': int(ICP.get_param('tbip_metabase_api.metabase_token_expiry', '10')),
        }

    def _generate_signed_url(self):
        """Generate a signed JWT embed URL for this dashboard.

        This uses the Metabase Embedding Secret Key to create a
        signed JWT token, which is the recommended way to embed
        dashboards securely.
        """
        self.ensure_one()
        config = self._get_metabase_config()

        if not config['site_url']:
            raise UserError(
                'Metabase Site URL is not configured. '
                'Go to Settings > Metabase Dashboard (API) to set it up.'
            )
        if not config['secret_key']:
            raise UserError(
                'Metabase Embedding Secret Key is not configured. '
                'Go to Settings > Metabase Dashboard (API) to set it up.'
            )

        # Build JWT payload per Metabase static embedding spec
        payload = {
            "resource": {"dashboard": self.metabase_dashboard_id},
            "params": {},
            "exp": int(time.time()) + (config['token_expiry'] * 60),
        }

        token = jwt.encode(payload, config['secret_key'], algorithm="HS256")

        base_url = config['site_url'].rstrip('/')
        embed_url = f"{base_url}/embed/dashboard/{token}#bordered=false&titled=true"
        return embed_url

    def action_check_embedding_status(self):
        """Check if this dashboard is enabled for embedding in Metabase via API."""
        self.ensure_one()
        config = self._get_metabase_config()

        if not config['site_url'] or not config['api_key']:
            raise UserError('Metabase Site URL and API Key must be configured.')

        base_url = config['site_url'].rstrip('/')
        try:
            response = req.get(
                f"{base_url}/api/dashboard/{self.metabase_dashboard_id}",
                headers={
                    'x-api-key': config['api_key'],
                    'Content-Type': 'application/json',
                },
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json()
                is_embedding_enabled = data.get('enable_embedding', False)
                self.write({'enable_embedding': is_embedding_enabled})

                status = 'Enabled' if is_embedding_enabled else 'Not enabled'
                message = (
                    f'Embedding status for "{self.name}":\n\n'
                    f'Status: {status}\n'
                    f'Metabase Dashboard ID: {self.metabase_dashboard_id}\n\n'
                )
                if is_embedding_enabled:
                    message += 'You can now view this dashboard in Odoo.'
                else:
                    message += 'Please enable embedding in Metabase: Dashboard > Share > Embed > Publish'

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Embedding Status',
                        'message': message,
                        'type': 'success' if is_embedding_enabled else 'warning',
                        'sticky': True,
                        'next': {'type': 'ir.actions.act_window_close'},
                    },
                }
            elif response.status_code == 404:
                raise UserError(
                    f'Dashboard with ID {self.metabase_dashboard_id} not found in Metabase.'
                )
            else:
                raise UserError(
                    f'Failed to check dashboard status.\n'
                    f'Status: {response.status_code}'
                )
        except req.exceptions.ConnectionError:
            raise UserError(
                f'Cannot connect to Metabase at {base_url}.'
            )

    def action_open_in_metabase(self):
        """Open this dashboard directly in Metabase in a new tab."""
        self.ensure_one()
        config = self._get_metabase_config()
        if not config['site_url']:
            raise UserError('Metabase Site URL is not configured.')

        base_url = config['site_url'].rstrip('/')
        return {
            'type': 'ir.actions.act_url',
            'url': f"{base_url}/dashboard/{self.metabase_dashboard_id}",
            'target': 'new',
        }
