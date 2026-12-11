import requests
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class MetabaseConfig(models.Model):
    _name = 'metabase.config'
    _description = 'Metabase Configuration'
    _rec_name = 'name'

    name = fields.Char(string='Name', required=True)
    metabase_url = fields.Char(
        string='Metabase URL',
        required=True,
        help='Base URL of your Metabase instance, e.g. http://localhost:3000',
    )
    metabase_api_key = fields.Char(
        string='Metabase Api key',
        required=True,
        help='Metabase API key. Generate one in Metabase Admin > API Keys.',
    )
    dashboard_ids = fields.One2many(
        'metabase.dashboard',
        'config_id',
        string='Metabase Dashboards',
    )

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _get_headers(self):
        self.ensure_one()
        return {
            'x-api-key': self.metabase_api_key,
            'Content-Type': 'application/json',
        }

    def _metabase_get(self, endpoint):
        self.ensure_one()
        url = self.metabase_url.rstrip('/') + endpoint
        try:
            response = requests.get(url, headers=self._get_headers(), timeout=10, verify=False)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            raise UserError(_('Cannot connect to Metabase at %s') % self.metabase_url)
        except requests.exceptions.HTTPError as e:
            raise UserError(_('Metabase API error: %s') % str(e))
        except Exception as e:
            raise UserError(_('Unexpected error: %s') % str(e))

    # ------------------------------------------------------------------ #
    # Actions                                                              #
    # ------------------------------------------------------------------ #

    def action_check_connection(self):
        self.ensure_one()
        data = self._metabase_get('/api/user/current')
        email = data.get('email', '?')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Connection successful'),
                'message': _('Connected to Metabase as %s') % email,
                'type': 'success',
                'sticky': False,
            },
        }

    def action_fetch_dashboards(self):
        self.ensure_one()
        data = self._metabase_get('/api/dashboard')
        existing = {d.metabase_id: d for d in self.dashboard_ids}
        for item in data:
            metabase_id = item.get('id')
            public_uuid = item.get('public_uuid') or ''
            name = item.get('name', _('Unnamed'))
            if metabase_id in existing:
                existing[metabase_id].write({
                    'name': name,
                    'public_uuid': public_uuid,
                })
            else:
                self.env['metabase.dashboard'].create({
                    'config_id': self.id,
                    'metabase_id': metabase_id,
                    'name': name,
                    'public_uuid': public_uuid,
                })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Dashboards fetched'),
                'message': _('%d dashboards synced from Metabase') % len(data),
                'type': 'success',
                'sticky': False,
            },
        }
