# -*- coding: utf-8 -*-
from odoo import fields, models


class BillType(models.Model):
    _inherit = 'bill.type'
    _order = 'priority asc, name asc' 

    priority = fields.Integer(
        string="Priority",
        default=0,
       
    )