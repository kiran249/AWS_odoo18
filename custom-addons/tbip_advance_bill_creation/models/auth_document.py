from odoo import models,fields,_

class AuthDocumentRecord(models.Model):
    _inherit = "auth.document.record"

    move_line_id = fields.Many2one(
        comodel_name='account.move.line',
        string='Invoice Line',
        help="Links this document to a specific invoice/bill line. "
             "Only applicable for documents attached to a Vendor Bill / Invoice.",
    )