# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError

STAMP_CATEGORY_XMLID = "tbip_stamp_maintenance.product_category_fiscal_stamps"


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_stamp_product = fields.Boolean(
        string="Fiscal Stamp / Valuable Document",
        compute="_compute_is_stamp_product", store=True, readonly=False,
    )
    is_serial_range_tracked = fields.Boolean(
        string="Track by Serial Range",
        compute="_compute_is_serial_range_tracked",
        store=True,
        readonly=False,
        help="Generic flag: any product using serial-range tracking "
             "(large batches split into sub-ranges on issuance/use, "
             "instead of one lot per unit). Stamps set this "
             "automatically; a future product type can set its own "
             "boolean the same way and reuse the same splitting engine.",
    )

    @api.depends("categ_id")
    def _compute_is_stamp_product(self):
        stamp_categ = self.env.ref(STAMP_CATEGORY_XMLID, raise_if_not_found=False)
        for product in self:
            if stamp_categ and product.categ_id.id == stamp_categ.id:
                product.is_stamp_product = True
            elif not product._origin.is_stamp_product:
                product.is_stamp_product = False

    @api.depends("is_stamp_product")
    def _compute_is_serial_range_tracked(self):
        for product in self:
            if product.is_stamp_product:
                product.is_serial_range_tracked = True
            elif not product._origin.is_serial_range_tracked:
                product.is_serial_range_tracked = False

    @api.constrains("is_serial_range_tracked", "tracking")
    def _check_serial_range_requires_lot(self):
        for product in self:
            if product.is_serial_range_tracked and product.tracking != "lot":
                raise ValidationError(
                    "%s must be tracked By Lots - required for serial-"
                    "range tracking." % product.display_name
                )


class ProductProduct(models.Model):
    _inherit = "product.product"

    stamp_face_value = fields.Float(
        string="Stamp Denomination Value", digits='Product Price',
        help="Face value of this specific denomination/variant, set per "
             "variant since different denominations have different "
             "face values.",
    )

    @api.depends("product_template_attribute_value_ids.price_extra",
                 "stamp_face_value", "list_price")
    def _compute_product_price_extra(self):
        super()._compute_product_price_extra()
        for product in self:
            if product.is_stamp_product and product.stamp_face_value:
                product.price_extra = product.stamp_face_value - product.list_price