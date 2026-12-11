from odoo import fields, models,api, _
from odoo.exceptions import ValidationError

class PurchaseOrderCancellation(models.Model):
    _name = "purchase.order.cancellation"
    _description = "Purchase Order Cancellation"

    purchase_order_id = fields.Many2one('purchase.order',
        required=True,
        ondelete='cascade'
    )
    justification = fields.Text(required=True)

    cancelled_by = fields.Many2one(
        "res.users",
        default=lambda self: self.env.user,
        readonly=True,
    )
    cancelled_on = fields.Datetime(
        default=fields.Datetime.now,
        readonly=True,
    )
