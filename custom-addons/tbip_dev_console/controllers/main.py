import json

from odoo import http
from odoo.http import request, Response
from odoo.addons.tbip_dev_console.models.dev_console import (
    register_uid, heartbeat_uid, unregister_uid, drain_logs,
)


class DevConsoleController(http.Controller):

    @http.route('/dev_console/register', type='json', auth='user')
    def register(self):
        """Register — does group check once here."""
        if not request.env.user.has_group('tbip_dev_console.group_dev_console_access'):
            return {'status': 'denied'}
        register_uid(request.env.uid)
        return {'status': 'ok'}

    @http.route('/dev_console/unregister', type='json', auth='user')
    def unregister(self):
        unregister_uid(request.env.uid)
        return {'status': 'ok'}

    @http.route('/dev_console/poll', type='http', auth='user', methods=['GET'], csrf=False)
    def poll(self):
        """Lightweight poll — no ORM, no group check.
        Auth='user' ensures only logged-in users hit this.
        If uid has no buffer (not registered), returns [].
        """
        uid = request.env.uid
        heartbeat_uid(uid)
        logs = drain_logs(uid)
        return Response(
            json.dumps(logs),
            content_type='application/json',
            headers={'Cache-Control': 'no-store'},
        )
