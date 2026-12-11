from odoo import models, fields


class BillClaimType(models.Model):
    _name = 'bill.claim.type'
    _description = 'Bill Claim Type'
    _rec_name = 'name'
    _order = 'name'

    name = fields.Char(string='Name', required=True)

    claim_type = fields.Selection(
        selection=[
            ('advance', 'Advance'),
        ],
        string='Claim Type',
        required=True,
    )
    