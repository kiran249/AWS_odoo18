from odoo import http
from odoo.http import request


class MetabaseController(http.Controller):

    @http.route('/metabase/dashboard/<int:dashboard_id>', auth='user', type='http')
    def dashboard_embed(self, dashboard_id, **kwargs):
        dashboard = request.env['metabase.dashboard'].browse(dashboard_id)
        if not dashboard.exists():
            return request.not_found()
        if not dashboard.public_uuid:
            return request.render('tbip_metabase_connector.no_uuid_template', {
                'dashboard': dashboard,
            })
        embed_url = '%s/public/dashboard/%s' % (
            dashboard.config_id.metabase_url.rstrip('/'),
            dashboard.public_uuid,
        )
        return request.render('tbip_metabase_connector.dashboard_embed_template', {
            'dashboard': dashboard,
            'embed_url': embed_url,
        })
