from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class SupplierInfo(models.Model):
    _inherit = "product.supplierinfo"
    _order = "id asc"

    max_qty = fields.Float(string="Maximum Quantity")
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year', string="Fiscal Year",domain=[("state", "=", "open")]
       )
    
    fiscal_period_id = fields.Many2one(
        'account.fiscal.period', string="Fiscal Period")
    
    @api.onchange("date_start", "date_end")
    def _onchange_price_validity(self):
        parent = self.purchase_requisition_id or self.purchase_requisition_line_id
        if not parent:
            return

        if self.date_start and self.date_start < parent.date_start:
            raise ValidationError(
                _("The Start date (%s) cannot be earlier than the Agreement Start Date (%s).")
                % (self.date_start, parent.date_start)
            )

        if self.date_end and self.date_end > parent.date_end:
            raise ValidationError(
                _("The End date (%s) cannot be later than the Agreement End Date (%s).")
                % (self.date_end, parent.date_end)
            )
        
        if self.date_start and self.date_end and self.date_end < self.date_start:
            raise ValidationError(
                _("The End date (%s) cannot be earlier than the Start date (%s).")
                % (self.date_end, self.date_start)
            )
        

    @api.onchange("min_qty", "max_qty")
    def _onchange_quantity_range(self):
        if self.purchase_requisition_id.agreement_type != 'standard':
            if self.min_qty and self.max_qty and self.min_qty > self.max_qty:
                raise ValidationError(_("Minimum Quantity cannot be greater than Maximum Quantity."))

            # if not self.min_qty:
            #     return

            siblings = self.env["product.supplierinfo"]

            parent_line = getattr(self, "purchase_requisition_line_id", False)
            if parent_line:
                siblings |= parent_line.supplier_info_ids - self
            if self.purchase_requisition_id:
                siblings |= self.search([
                    ("id", "!=", self.id),
                    ("product_id", "=", self.product_id.id),
                    ("partner_id", "=", self.partner_id.id),
                    ("purchase_requisition_id", "=", self.purchase_requisition_id.id),
                ])
            for other in siblings:
                if self.purchase_requisition_id.agreement_type == 'min_delivery':
                    if self.min_qty != 0 and self.min_qty < self.purchase_requisition_line_id.min_qty:
                        raise UserError(_("The Minimum Quantity for each supplier must be equal or greater than the Agreement's Minimum quantity."))
                elif self.purchase_requisition_id.agreement_type == 'max_delivery':
                            print("Max Qty:",self.max_qty ,"Parent Max Qty:",self.purchase_requisition_line_id.max_qty)
                            if self.max_qty > self.purchase_requisition_line_id.max_qty:
                                raise UserError(_("The Maximum Quantity for each supplier must be less than or equal the Agreement's Maximum quantity."))
                            if self.min_qty > self.purchase_requisition_line_id.max_qty:
                                raise UserError(_("The Minimum Quantity for each supplier must be less than or equal the Agreement's Maximum quantity."))
                if other == self:
                    continue
                if (other.product_id == self.product_id and
                    other.partner_id == self.partner_id and
                    other.purchase_requisition_id == self.purchase_requisition_id):
                    if self.min_qty != 0:
                        if other.min_qty <= self.min_qty:
                            if other.max_qty != 0:
                                if self.min_qty <= other.max_qty:
                                    raise ValidationError(_(
                                        "Quantity %(qty)s already falls within the range %(omin)s - %(omax)s "
                                        "for supplier %(supplier)s."
                                    ) % {
                                        "qty": self.min_qty,
                                        "omin": other.min_qty,
                                        "omax": other.max_qty,
                                        "supplier": self.partner_id.display_name,
                                    })
        # else:
        #     siblings = self.env["product.supplierinfo"]

        #     parent_line = getattr(self, "purchase_requisition_line_id", False)
        #     if parent_line:
        #         siblings |= parent_line.supplier_info_ids - self
        #     if self.purchase_requisition_id:
        #         siblings |= self.search([
        #             ("id", "!=", self.id),
        #             ("product_id", "=", self.product_id.id),
        #             ("partner_id", "=", self.partner_id.id),
        #             ("purchase_requisition_id", "=", self.purchase_requisition_id.id),
        #         ])
        #     for other in siblings:
        #         if self.purchase_requisition_id.agreement_type == 'standard':
        #             if self.min_qty != 0 and self.min_qty > self.purchase_requisition_line_id.min_qty:
        #                 raise UserError("The Quantity for each supplier must be equal or greater than the Agreement's Minimum quantity.")
                    
                    
            