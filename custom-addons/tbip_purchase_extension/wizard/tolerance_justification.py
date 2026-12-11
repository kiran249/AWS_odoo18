from odoo import fields, models,api, _
from odoo.exceptions import ValidationError


class PurchaseToleranceJustification(models.TransientModel):
    _name = "purchase.tolerance.justification"
    _description = "Purchase Tolerance Justification"

    purchase_id = fields.Many2one(
        'purchase.order',
        required=True)
    procurement_plan_line_id = fields.Many2one(
        'procurement.plan.line',
        readonly=True)
    purchase_line_id = fields.Many2one(
    'purchase.order.line',
    required=True
    )

    estimated_amount = fields.Float(readonly=True)
    requested_amount = fields.Float(
    compute="_compute_requested_amount",
    store=True,
)
    tolerance = fields.Float(readonly=True)
    product_id = fields.Many2one(
    'product.product',
    readonly=True)
    estimated_qty = fields.Float(string="Estimated Qty", readonly=True)  
    requested_qty = fields.Float(
        string="Requested Quantity")
    estimated_unit_price = fields.Float(
        string="Estimated Unit Price",
        readonly=True)
    requested_unit_price = fields.Float(
        string="Requested Unit Price",
        )
    justify = fields.Boolean(
        string="I justify exceeding the tolerance",
        required=True)
    justification = fields.Text()
    allowed_amount = fields.Float(readonly=True)

    @api.depends('requested_qty', 'requested_unit_price')
    def _compute_requested_amount(self):
        for rec in self:
            rec.requested_amount = (
                rec.requested_qty * rec.requested_unit_price
            )

    def action_confirm(self):
        self.ensure_one()

        if not self.justify:
            raise ValidationError(_("Please enable justification."))

        if not self.justification:
            raise ValidationError(_("Please enter justification."))
        self.purchase_line_id.write({
            'is_justified': "True",
            'product_qty': self.requested_qty,
            'price_unit': self.requested_unit_price,
        })
        return {
        'type': 'ir.actions.act_window_close'
        }

