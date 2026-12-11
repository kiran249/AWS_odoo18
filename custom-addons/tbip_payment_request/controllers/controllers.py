# -*- coding: utf-8 -*-
# from odoo import http


# class TbipPaymentRequest(http.Controller):
#     @http.route('/tbip_payment_request/tbip_payment_request', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/tbip_payment_request/tbip_payment_request/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('tbip_payment_request.listing', {
#             'root': '/tbip_payment_request/tbip_payment_request',
#             'objects': http.request.env['tbip_payment_request.tbip_payment_request'].search([]),
#         })

#     @http.route('/tbip_payment_request/tbip_payment_request/objects/<model("tbip_payment_request.tbip_payment_request"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('tbip_payment_request.object', {
#             'object': obj
#         })

