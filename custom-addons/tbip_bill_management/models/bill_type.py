from odoo import models, fields


class BillType(models.Model):
    _inherit = 'bill.type'

    bill_type = fields.Selection(
        selection_add=[
            ('disaster_bill', 'Disaster Recovery'),
            ('advance_settlement_bill','Advance Settlement'),
            ('technical_revenue_bill','Technical Revenue'),
            ('retention_bill','Retention Bill'),
        ],
        ondelete={
           'disaster_bill': 'cascade',
           'advance_settlement_bill': 'cascade',
           'technical_revenue_bill': 'cascade',
           'retention_bill': 'cascade',
        }
    )

class BeneficiaryType(models.Model):
    _inherit = 'beneficiary.type'

    beneficiary_type = fields.Selection(
        selection_add=[
            ('internal_vendor', 'Internal Vendor'),
           
        ],
        ondelete={
          'internal_vendor': 'cascade'
           
        }
    )