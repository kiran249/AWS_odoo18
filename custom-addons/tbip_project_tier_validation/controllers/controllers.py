# -*- coding: utf-8 -*-
# from odoo import http


# class TbipProjectTierValidation(http.Controller):
#     @http.route('/tbip_project_tier_validation/tbip_project_tier_validation', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/tbip_project_tier_validation/tbip_project_tier_validation/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('tbip_project_tier_validation.listing', {
#             'root': '/tbip_project_tier_validation/tbip_project_tier_validation',
#             'objects': http.request.env['tbip_project_tier_validation.tbip_project_tier_validation'].search([]),
#         })

#     @http.route('/tbip_project_tier_validation/tbip_project_tier_validation/objects/<model("tbip_project_tier_validation.tbip_project_tier_validation"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('tbip_project_tier_validation.object', {
#             'object': obj
#         })

