import logging

import requests as req

from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


def _notify(title, message, kind='success'):
    """Client notification. Unlike raising UserError, this does not roll back
    the transaction, so records written before it are kept."""
    return {
        'type': 'ir.actions.client',
        'tag': 'display_notification',
        'params': {
            'title': title,
            'message': message,
            'type': kind,
            'sticky': kind != 'success',
        },
    }


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    metabase_site_url = fields.Char(
        string='Metabase Site URL',
        config_parameter='tbip_metabase_api.metabase_site_url',
        help='Base URL of your Metabase instance (e.g. http://localhost:4000). '
             'Must be reachable from the Odoo server.',
    )
    metabase_api_key = fields.Char(
        string='Metabase API Key',
        config_parameter='tbip_metabase_api.metabase_api_key',
        help='API Key from Metabase Admin > Settings > Authentication > API Keys. '
             'Used to discover dashboards and authenticate API calls.',
    )
    metabase_secret_key = fields.Char(
        string='Metabase Embedding Secret Key',
        config_parameter='tbip_metabase_api.metabase_secret_key',
        help='Secret key from Metabase Admin > Embedding > Static embedding. '
             'Used to sign JWT tokens for secure iframe embedding.',
    )
    metabase_token_expiry = fields.Integer(
        string='Token Expiry (minutes)',
        config_parameter='tbip_metabase_api.metabase_token_expiry',
        default=10,
        help='JWT token expiry time in minutes. Default: 10 minutes.',
    )

    def action_test_metabase_connection(self):
        """Test the connection to Metabase using the API key."""
        self.ensure_one()
        ICP = self.env['ir.config_parameter'].sudo()
        site_url = ICP.get_param('tbip_metabase_api.metabase_site_url', '')
        api_key = ICP.get_param('tbip_metabase_api.metabase_api_key', '')

        if not site_url or not api_key:
            raise UserError('Please save the Metabase Site URL and API Key first.')

        base_url = site_url.rstrip('/')
        try:
            response = req.get(
                f'{base_url}/api/user/current',
                headers={
                    'x-api-key': api_key,
                    'Content-Type': 'application/json',
                },
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json()
                name = data.get('common_name', data.get('email', 'Unknown'))
                return _notify(
                    'Connection successful',
                    f'Connected to {base_url} as {name}.',
                )
            elif response.status_code == 401:
                raise UserError(
                    'Authentication failed.\n\n'
                    'The API key is invalid or has been revoked. '
                    'Please check your API key in Metabase Admin > Authentication > API Keys.'
                )
            else:
                raise UserError(
                    f'Connection failed.\n\n'
                    f'Status code: {response.status_code}\n'
                    f'Response: {response.text[:500]}'
                )
        except req.exceptions.ConnectionError:
            raise UserError(
                f'Cannot connect to Metabase at {base_url}.\n\n'
                'Make sure Metabase is running and the URL is reachable from the Odoo server.'
            )
        except req.exceptions.Timeout:
            raise UserError(
                f'Connection to Metabase timed out.\n\n'
                f'URL: {base_url}'
            )

    def action_sync_dashboards(self):
        """Fetch all dashboards from Metabase API and create/update records in Odoo."""
        self.ensure_one()
        ICP = self.env['ir.config_parameter'].sudo()
        site_url = ICP.get_param('tbip_metabase_api.metabase_site_url', '')
        api_key = ICP.get_param('tbip_metabase_api.metabase_api_key', '')

        if not site_url or not api_key:
            raise UserError('Please save the Metabase Site URL and API Key first.')

        base_url = site_url.rstrip('/')
        headers = {'x-api-key': api_key, 'Content-Type': 'application/json'}
        try:
            # Fetch all dashboards via API. Newer Metabase versions may not
            # serve the list endpoint; fall back to the search API.
            response = req.get(f'{base_url}/api/dashboard/', headers=headers, timeout=15)
            if response.status_code in (400, 404, 405):
                response = req.get(
                    f'{base_url}/api/search',
                    params={'models': 'dashboard', 'archived': 'false'},
                    headers=headers,
                    timeout=15,
                )
            if response.status_code != 200:
                raise UserError(
                    f'Failed to fetch dashboards from Metabase.\n'
                    f'Status: {response.status_code}\n'
                    f'Response: {response.text[:500]}'
                )

            dashboards = response.json()
            if not isinstance(dashboards, list):
                # Some Metabase versions wrap in a dict
                dashboards = dashboards.get('data', dashboards.get('results', []))

            # active_test=False: also match archived records, otherwise
            # re-syncing one would hit the unique Metabase-ID constraint.
            Dashboard = self.env['metabase.dashboard'].sudo().with_context(active_test=False)
            created = 0
            updated = 0
            skipped = 0

            for mb_dash in dashboards:
                if mb_dash.get('model', 'dashboard') != 'dashboard':
                    skipped += 1
                    continue
                mb_id = mb_dash.get('id')
                mb_name = mb_dash.get('name', f'Dashboard {mb_id}')
                mb_desc = mb_dash.get('description', '')
                mb_archived = mb_dash.get('archived', False)

                if not mb_id:
                    skipped += 1
                    continue

                # Check if dashboard already exists
                existing = Dashboard.search([
                    ('metabase_dashboard_id', '=', mb_id),
                ], limit=1)

                vals = {
                    'name': mb_name,
                    'metabase_dashboard_id': mb_id,
                    'description': mb_desc or '',
                    'active': not mb_archived,
                }

                if existing:
                    existing.write(vals)
                    updated += 1
                else:
                    Dashboard.create(vals)
                    created += 1

            return _notify(
                'Sync complete',
                f'Created: {created}, updated: {updated}, skipped: {skipped} '
                f'(total from Metabase: {len(dashboards)}).',
            )

        except req.exceptions.ConnectionError:
            raise UserError(
                f'Cannot connect to Metabase at {base_url}.\n\n'
                'Make sure Metabase is running and accessible.'
            )
        except req.exceptions.Timeout:
            raise UserError(f'Connection to Metabase timed out.\nURL: {base_url}')
