from odoo import api, fields, models, _

class BillCorrectionTag(models.Model):
    _name = 'bill.correction.tag'
    _description = 'Bill Correction Tag'

    name = fields.Char(required=True,translate=True)
    color = fields.Integer(string="Color")