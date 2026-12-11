import json
import time
import logging
import traceback

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class DevConsoleController(http.Controller):

    @http.route('/dev_console/register', type='json', auth='user')
    def register_session(self):
        """Register user for console streaming."""
        if not request.env.user.has_group('tbip_dev_console.group_dev_console_access'):
            return {'status': 'denied', 'message': 'Access denied'}
        return request.env['dev.console.mixin'].register_session()

    @http.route('/dev_console/unregister', type='json', auth='user')
    def unregister_session(self):
        """Unregister user from console streaming."""
        return request.env['dev.console.mixin'].unregister_session()

    @http.route('/dev_console/heartbeat', type='json', auth='user')
    def heartbeat(self):
        """Keep session alive."""
        if not request.env.user.has_group('tbip_dev_console.group_dev_console_access'):
            return {'status': 'denied'}
        return request.env['dev.console.mixin'].heartbeat()

    @http.route('/dev_console/fullpage', type='http', auth='user', website=False)
    def fullpage_console(self):
        """Serve the full-page console view."""
        if not request.env.user.has_group('tbip_dev_console.group_dev_console_access'):
            return request.redirect('/odoo')
        return request.render('tbip_dev_console.dev_console_fullpage')
