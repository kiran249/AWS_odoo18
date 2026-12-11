from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
import re


class ResPartner(models.Model):
    _inherit = 'res.partner'

    supplier_reference = fields.Char(
    string="Vendor Reference",
    copy=False,
    readonly=True,
    )
    vendor_type = fields.Selection(
        [
            ("local", "Local"),
            ("foreign", "Foreign"),
        ],
        string="Vendor Type",
        required=True,
        default="local",
    )

    allowed_country_ids = fields.Many2many(
        "res.country",
        compute="_compute_allowed_country_ids",
    )
    major_change_pending = fields.Boolean(
        string="Major Changes Pending Approval",
        default=False,
        copy=False,
        readonly=True,
    )
    major_change_snapshot = fields.Json(
    string="Major Change Snapshot",
    copy=False,
    readonly=True,
    )
    validity_extension_justification = fields.Text(
        string="Justification", copy=False, tracking=True,
        help="Required when the validity is extended.")
    approved_valid_to = fields.Date(
        string="Approved Valid To", copy=False, readonly=True,
        help="Valid To date as it was when the vendor was last approved.",
    )
    validity_extension_required = fields.Boolean(
        compute="_compute_validity_extension_required",
    )
    bank_details_approved = fields.Boolean(copy=False, readonly=True)

    @api.depends("valid_to", "approved_valid_to")
    def _compute_validity_extension_required(self):
        for partner in self:
            partner.validity_extension_required = bool(
                partner.valid_to
                and partner.approved_valid_to
                and partner.valid_to > partner.approved_valid_to
            )

    @api.onchange("valid_to")
    def _onchange_valid_to_clear_justification(self):
        # the date went back to the approved one: the reason is no longer needed
        if not self.validity_extension_required:
            self.validity_extension_justification = False

    @api.constrains("valid_to", "approved_valid_to", "validity_extension_justification")
    def _check_validity_extension_justification(self):
        for partner in self:
            if partner.validity_extension_required and not (
                partner.validity_extension_justification or ""
            ).strip():
                raise ValidationError(_("The validity extension must be justified. Please fill the Reason."))


    def _serialize_major_value(self, record, field_name):
        field = record._fields[field_name]
        value = record[field_name]

        if field.type == 'many2one':
            return value.id if value else False

        elif field.type in ('one2many', 'many2many'):
            return sorted(value.ids)

        elif field.type == 'date':
            return fields.Date.to_string(value) if value else False

        elif field.type == 'datetime':
            return fields.Datetime.to_string(value) if value else False

        return value if value is not None else False


    def _get_major_change_snapshot(self):
        self.ensure_one()

        configuration = self.env['major.change.configuration'].search([
            ('model_id.model', '=', self._name),
        ], limit=1)

        if not configuration:
            return {}

        snapshot = {}

        for field in configuration.major_field_ids:
            field_name = field.name
            field_type = self._fields[field_name].type
            value = self[field_name]

            if field_type == 'one2many':
                relation_config = configuration.line_ids.filtered(
                    lambda line: line.field_id.name == field_name
                )

                child_fields = relation_config.related_field_ids

                snapshot[field_name] = sorted([
                    {
                        'id': child.id,
                        'values': {
                            child_field.name: self._serialize_major_value(
                                child, child_field.name
                            )
                            for child_field in child_fields
                        },
                    }
                    for child in value
                ], key=lambda item: item['id'])

            else:
                snapshot[field_name] = self._serialize_major_value(
                    self, field_name
                )

        return snapshot

    # def _has_major_changes(self):
    #     self.ensure_one()
    #     # Never approved: there is no approved baseline to compare with, so the first
    #     # approval is a normal approval, not a major change.
    #     if self.is_new:
    #         return False

    #     previous_values = self.major_change_snapshot or {}
    #     current_values = self._get_major_change_snapshot()

        return previous_values != current_values
    def _has_major_changes(self):
        self.ensure_one()

        # First approval is not a major change.
        if self.is_new:
            return False

        previous_values = dict(self.major_change_snapshot or {})
        current_values = dict(self._get_major_change_snapshot())

        # Handle substatus separately.
        configuration = self.env['major.change.configuration'].search([
            ('model_id.model', '=', self._name),
        ], limit=1)

        sub_status_configured = configuration.major_field_ids.filtered(
            lambda field: field.name == 'sub_status_id'
        )

        if sub_status_configured:
            previous_sub_status_id = previous_values.pop(
                'sub_status_id', False
            )
            current_values.pop('sub_status_id', None)

            current_sub_status = self.sub_status_id

            if (
                current_sub_status
                and current_sub_status.status_type in ('suspended', 'blacklisted')
                and current_sub_status.id != previous_sub_status_id
            ):
                return True

        return previous_values != current_values  

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(
            view_id, view_type, **options
        )
        if view_type == 'form':
            for node in arch.xpath("//field[@name='vat']"):
                node.set('widget', 'char_counter')
        return arch, view

    def _check_vendor_bank_account(self):
        """Method to check atleast one bank account"""
        for rec in self:
            if rec._name != 'res.partner':
                continue
            # Skip child contacts and addresses.
            if rec.parent_id:
                continue
            if not rec.bank_ids:
                raise ValidationError(_(
                    "You cannot request approval for vendor '%s' without a bank account.\n"
                    "Please add at least one bank account in the Invoicing tab and try again."
                ) % rec.display_name)

    def _validate_vendor_tin(self, company_type, vat, parent_id=False):
        # Skip child contacts and addresses.
        if parent_id:
            return
        vat = (vat or "").strip()
        # Skip validation when TIN is empty.
        if not vat:
            return
        if company_type == "person":
            if not re.fullmatch(r"P\d{11}", vat):
                raise ValidationError(_(
                    "For Individual Vendors, TIN must start with 'P' "
                    "followed by exactly 11 digits.\n\n"
                    "Example: P12345678901"
                ))

        elif company_type == "company":
            if not re.fullmatch(r"\d{12}", vat):
                raise ValidationError(_(
                    "For Company Vendors, TIN must contain exactly "
                    "12 numeric digits.\n\n"
                    "Example: 123456789012"
                ))

    @api.depends("vendor_type")
    def _compute_allowed_country_ids(self):
        all_countries = self.env["res.country"].search([])

        for record in self:
            if record.vendor_type == "local":
                company_country = self.env.company.country_id
                record.allowed_country_ids = company_country
            else:
                record.allowed_country_ids = all_countries


    @api.onchange("vendor_type")
    def _onchange_vendor_type(self):
        if self.vendor_type == "local":
            self.country_id = self.env.company.country_id or False
        else:
            self.country_id = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_type = vals.get("company_type", "person")
            vat = vals.get("vat", "")
            parent_id = vals.get("parent_id", False)

            self._validate_vendor_tin(
                company_type,
                vat,
                parent_id,
            )
        return super().create(vals_list)             
    
    def write(self, vals):
        vals = vals.copy()
        for partner in self:
            company_type = vals.get(
                "company_type",
                partner.company_type,
            )
            vat = vals.get("vat", partner.vat)
            parent_id = vals.get(
                "parent_id",
                partner.parent_id.id,
            )
            self._validate_vendor_tin(
                company_type,
                vat,
                parent_id,
            )
        res = super().write(vals)
        if vals.get("state") == "approved":
            for partner in self:
                if not partner.supplier_reference:
                    partner.supplier_reference = (
                        self.env["ir.sequence"].next_by_code(
                            "res.partner.supplier.approved"
                        ) or "/"
                    )

                partner.sudo().with_context(skip_major_change_detection=True).write({
                "major_change_snapshot": (
                    partner._get_major_change_snapshot()
                ),
                "major_change_pending": False,
                # NEW: remember the approved validity, clear the reason (the chatter keeps it)
                "approved_valid_to": partner.valid_to,
                "validity_extension_justification": False,
                "bank_details_approved": True, 
                })
                partner.bank_ids._set_approved_baseline()

        return res
    