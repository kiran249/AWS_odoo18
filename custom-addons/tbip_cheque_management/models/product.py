# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError

CHEQUE_CATEGORY_XMLID = "tbip_cheque_management.product_category_cheques"

CHEQUE_ATTRIBUTE_ROLES = [
    ("cheque_type", "Cheque Type"),
    ("booklet_type", "Booklet Type"),
]


class ProductAttribute(models.Model):
    _inherit = "product.attribute"

    cheque_attribute_role = fields.Selection(
        CHEQUE_ATTRIBUTE_ROLES, string="Cheque Attribute",
        help="Marks this attribute as the Cheque Type or the Booklet Type "
             "of cheque products. Every cheque product must use one "
             "attribute of each.",
    )


class ProductAttributeValue(models.Model):
    _inherit = "product.attribute.value"

    cheque_attribute_role = fields.Selection(
        related="attribute_id.cheque_attribute_role",
    )
    cheque_leaves = fields.Integer(
        string="Leaves per Booklet",
        help="For Booklet Type values: number of leaves (e.g. 25, 50, 100). "
             "Used as the default Leaves per Booklet of cheque variants.",
    )


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_cheque_product = fields.Boolean(
        string="Cheque Book",
        compute="_compute_is_cheque_product",
        store=True,
        readonly=False,
    )
    warning_cheque_limit = fields.Integer(
        string="Warning Cheque Limit",
        compute="_compute_warning_cheque_limit",
        store=True,
        readonly=False,
        help="Minimum number of unused cheque leaves per treasury location "
             "and bank account. An alert is raised when the unused leaves "
             "fall below this limit. Defaults from Settings > Cheque "
             "Management, but can be overridden individually per product.",
    )

    @api.depends("categ_id")
    def _compute_is_cheque_product(self):
        cheque_categ = self.env.ref(CHEQUE_CATEGORY_XMLID, raise_if_not_found=False)
        for product in self:
            if cheque_categ and product.categ_id.id == cheque_categ.id:
                product.is_cheque_product = True
            elif not product._origin.is_cheque_product:
                product.is_cheque_product = False

    @api.depends("is_cheque_product")
    def _compute_warning_cheque_limit(self):
        default_limit = self.env.company.warning_cheque_limit
        for product in self:
            if product.is_cheque_product and not product._origin.warning_cheque_limit:
                product.warning_cheque_limit = default_limit
            elif not product.is_cheque_product:
                product.warning_cheque_limit = 0

    @api.constrains("is_cheque_product", "attribute_line_ids")
    def _check_cheque_attributes(self):
        """A cheque product must define its Cheque Type and Booklet Type
        as attributes (one variant per type / booklet combination)."""
        for template in self.filtered("is_cheque_product"):
            roles = set(template.attribute_line_ids.mapped(
                "attribute_id.cheque_attribute_role"))
            missing = [label for role, label in CHEQUE_ATTRIBUTE_ROLES
                       if role not in roles]
            if missing:
                raise ValidationError(
                    "Cheque product %s must have the following attribute(s): "
                    "%s. Mark the attributes in Inventory > Configuration > "
                    "Attributes (field 'Cheque Attribute')."
                    % (template.display_name, ", ".join(missing))
                )


class ProductProduct(models.Model):
    _inherit = "product.product"

    leaves_per_booklet = fields.Integer(string="Leaves per Booklet")
    cheque_type_value_id = fields.Many2one(
        "product.attribute.value", string="Cheque Type",
        compute="_compute_cheque_attribute_values",
    )
    booklet_type_value_id = fields.Many2one(
        "product.attribute.value", string="Booklet Type",
        compute="_compute_cheque_attribute_values",
    )

    @api.depends("product_template_attribute_value_ids")
    def _compute_cheque_attribute_values(self):
        for product in self:
            values = product.product_template_attribute_value_ids.mapped(
                "product_attribute_value_id")
            product.cheque_type_value_id = values.filtered(
                lambda v: v.attribute_id.cheque_attribute_role == "cheque_type")[:1]
            product.booklet_type_value_id = values.filtered(
                lambda v: v.attribute_id.cheque_attribute_role == "booklet_type")[:1]

    @api.model_create_multi
    def create(self, vals_list):
        products = super().create(vals_list)
        # Default Leaves per Booklet from the Booklet Type value (25 / 50 / 100)
        for product in products.filtered(
                lambda p: p.is_cheque_product and not p.leaves_per_booklet):
            leaves = product.booklet_type_value_id.cheque_leaves
            if leaves:
                product.leaves_per_booklet = leaves
        return products

    def _check_cheque_product_ready(self):
        """Used before cheque books are ordered or received."""
        for product in self.filtered("is_cheque_product"):
            product.product_tmpl_id._check_cheque_attributes()
            if product.leaves_per_booklet <= 0:
                raise ValidationError(
                    "%s has no Leaves per Booklet set. Set it on the product "
                    "variant (or on its Booklet Type value)."
                    % product.display_name
                )