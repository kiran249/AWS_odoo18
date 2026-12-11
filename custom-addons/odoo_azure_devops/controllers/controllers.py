# -*- coding: utf-8 -*-
# from odoo import http


# class OdooAzureDevops(http.Controller):
#     @http.route('/odoo_azure_devops/odoo_azure_devops', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/odoo_azure_devops/odoo_azure_devops/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('odoo_azure_devops.listing', {
#             'root': '/odoo_azure_devops/odoo_azure_devops',
#             'objects': http.request.env['odoo_azure_devops.odoo_azure_devops'].search([]),
#         })

#     @http.route('/odoo_azure_devops/odoo_azure_devops/objects/<model("odoo_azure_devops.odoo_azure_devops"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('odoo_azure_devops.object', {
#             'object': obj
#         })

