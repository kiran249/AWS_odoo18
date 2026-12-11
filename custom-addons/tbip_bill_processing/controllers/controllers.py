# -*- coding: utf-8 -*-
# from odoo import http


# class TbipBillProcessing(http.Controller):
#     @http.route('/tbip_bill_processing/tbip_bill_processing', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/tbip_bill_processing/tbip_bill_processing/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('tbip_bill_processing.listing', {
#             'root': '/tbip_bill_processing/tbip_bill_processing',
#             'objects': http.request.env['tbip_bill_processing.tbip_bill_processing'].search([]),
#         })

#     @http.route('/tbip_bill_processing/tbip_bill_processing/objects/<model("tbip_bill_processing.tbip_bill_processing"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('tbip_bill_processing.object', {
#             'object': obj
#         })

