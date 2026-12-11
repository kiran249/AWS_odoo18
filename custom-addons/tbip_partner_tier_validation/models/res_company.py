from odoo import models, fields, api, _

class ResCompany(models.Model):
    _inherit = 'res.company'

    partner_reference_sequence = fields.Many2one('ir.sequence', string="Customer Sequence")
    vendor_reference_sequence = fields.Many2one('ir.sequence', string="Vendor Sequence")

    company_customer_sequence = fields.Many2one(
        "ir.sequence",
        string="Company"
    )

    individual_customer_sequence = fields.Many2one(
        "ir.sequence",
        string="Individual"
    )

    company_vendor_sequence = fields.Many2one(
        "ir.sequence",
        string="Company"
    )

    individual_vendor_sequence = fields.Many2one(
        "ir.sequence",
        string="Individual"
    )