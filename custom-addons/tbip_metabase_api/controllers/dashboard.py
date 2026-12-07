import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class MetabaseDashboardController(http.Controller):

    @http.route('/metabase/dashboards', type='json', auth='user')
    def get_dashboards(self):
        """Return all active dashboards the current user is allowed to see,
        with signed JWT embed URLs generated server-side."""
        user = request.env.user
        dashboards = request.env['metabase.dashboard'].sudo().search([
            ('active', '=', True),
        ], order='sequence, id')

        result = []
        for dash in dashboards:
            if not dash.group_ids or (dash.group_ids & user.groups_id):
                try:
                    signed_url = dash._generate_signed_url()
                except Exception as e:
                    _logger.error(
                        'Failed to generate signed URL for dashboard %s: %s',
                        dash.name, str(e),
                    )
                    signed_url = ''
                result.append({
                    'id': dash.id,
                    'name': dash.name,
                    'url': signed_url,
                })
        return result

    @http.route('/metabase/dashboard/<int:dashboard_id>', type='json', auth='user')
    def get_dashboard(self, dashboard_id):
        """Return a single dashboard signed embed URL if user has access."""
        user = request.env.user
        dash = request.env['metabase.dashboard'].sudo().browse(dashboard_id)

        if not dash.exists() or not dash.active:
            return {'error': 'Dashboard not found'}

        if dash.group_ids and not (dash.group_ids & user.groups_id):
            return {'error': 'Access denied'}

        try:
            signed_url = dash._generate_signed_url()
        except Exception as e:
            _logger.error(
                'Failed to generate signed URL for dashboard %s: %s',
                dash.name, str(e),
            )
            return {'error': 'Failed to generate embed URL. Check Metabase settings.'}

        return {
            'id': dash.id,
            'name': dash.name,
            'url': signed_url,
        }
