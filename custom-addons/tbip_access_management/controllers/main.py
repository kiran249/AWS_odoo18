# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
import json


class TbipAccessController(http.Controller):

    @http.route('/tbip/access/flags', type='http', auth='user', methods=['GET'])
    def get_access_flags(self, **kwargs):
        flags = request.env['res.users']._get_tbip_flags()
        return request.make_response(
            json.dumps(flags),
            headers=[('Content-Type', 'application/json')],
        )
