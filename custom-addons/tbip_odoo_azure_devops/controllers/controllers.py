# -*- coding: utf-8 -*-
# from odoo import http


# class TbipOdooAzureDevops(http.Controller):
#     @http.route('/tbip_odoo_azure_devops/tbip_odoo_azure_devops', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/tbip_odoo_azure_devops/tbip_odoo_azure_devops/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('tbip_odoo_azure_devops.listing', {
#             'root': '/tbip_odoo_azure_devops/tbip_odoo_azure_devops',
#             'objects': http.request.env['tbip_odoo_azure_devops.tbip_odoo_azure_devops'].search([]),
#         })

#     @http.route('/tbip_odoo_azure_devops/tbip_odoo_azure_devops/objects/<model("tbip_odoo_azure_devops.tbip_odoo_azure_devops"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('tbip_odoo_azure_devops.object', {
#             'object': obj
#         })

