from odoo import models, fields

class ProcurementMethods(models.Model):
    _name = "procurement.methods"
    _description = "Procurement Methods"
    _rec_name = "name"

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True,translate=True)
    description = fields.Text(string="Description",translate=True)