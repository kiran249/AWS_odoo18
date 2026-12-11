from odoo import models, fields


class BillType(models.Model):
    _inherit = 'bill.type'

    bill_type = fields.Selection(
        selection_add=[
            ('smart_cash_request_bill','Smart Cash Request'),
            ('smart_cash_request_settlement_bill','Smart Cash Request Settlement'),
        ],
        ondelete={
           'smart_cash_request_bill': 'cascade',
           'smart_cash_request_settlement_bill': 'cascade',
           
        }
    )