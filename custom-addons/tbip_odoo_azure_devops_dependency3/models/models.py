# -*- coding: utf-8 -*-

# from odoo import models, fields, api


# class tbip_odoo_azure_devops(models.Model):
#     _name = 'tbip_odoo_azure_devops.tbip_odoo_azure_devops'
#     _description = 'tbip_odoo_azure_devops.tbip_odoo_azure_devops'

#     name = fields.Char()
#     value = fields.Integer()
#     value2 = fields.Float(compute="_value_pc", store=True)
#     description = fields.Text()
#
#     @api.depends('value')
#     def _value_pc(self):
#         for record in self:
#             record.value2 = float(record.value) / 100

