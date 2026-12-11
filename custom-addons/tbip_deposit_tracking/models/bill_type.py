from odoo import fields, models ,api,_


class BillType(models.Model):
    _inherit = "bill.type"   

    bill_type = fields.Selection(
        selection_add=[
            ("refund", "Refund Bill"),
        ],
        ondelete={
            "refund": "cascade",
        },
    )