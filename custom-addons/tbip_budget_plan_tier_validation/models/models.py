# -*- coding: utf-8 -*-

# from odoo import models, fields, api


# class tbip_budget_plan_tier_validation(models.Model):
#     _name = 'tbip_budget_plan_tier_validation.tbip_budget_plan_tier_validation'
#     _description = 'tbip_budget_plan_tier_validation.tbip_budget_plan_tier_validation'

#     name = fields.Char()
#     value = fields.Integer()
#     value2 = fields.Float(compute="_value_pc", store=True)
#     description = fields.Text()
#
#     @api.depends('value')
#     def _value_pc(self):
#         for record in self:
#             record.value2 = float(record.value) / 100

