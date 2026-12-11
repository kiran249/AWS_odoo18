from odoo import fields, models, api, _
from odoo.exceptions import ValidationError, UserError
from datetime import datetime
import re
from datetime import date

class ResPartner(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner','auth.document.mixin']

    # auth_document_ids = fields.One2many(
    #     "res.partner.auth.document", "partner_id", string="Authorization Documents"
    # )
    auth_person_name = fields.Many2one('res.users', string="Authorized By")
    valid_from = fields.Date(string="Valid From")
    valid_to = fields.Date(string="Valid To")
    
    #overwrited to change string
    vat = fields.Char(string='TIN', index=True,required=True,copy=False, help="The Tax Identification Number. Values here will be validated based on the country format. You can use '/' to indicate that the partner is not subject to tax.")
    
    
    
   
    @api.constrains('vat','parent_id')
    def _check_unique_vat(self):
        for rec in self:
            if rec.vat and not rec.parent_id:
                existing = self.search([
                    ('vat', '=', rec.vat),
                    ('parent_id', '=', False),
                    ('id', '!=', rec.id)
                ], limit=1)

                if existing:
                    raise ValidationError("TIN must be unique!")

    @api.onchange('name')
    def _check_unique_name(self):
        for rec in self:
            if self.search([('name', '=', rec.name), ('id', '!=', rec.id)], limit=1):
                print("Duplicate name found:", rec.name)
                raise ValidationError(f"A supplier with name '{rec.name}' already exists.")
            
            
    @api.onchange("email")
    def _check_email(self):
        regex = r"[^@]+@[^@]+\.[^@]+"
        for rec in self:
            if rec.email and not re.match(regex, rec.email):
                raise ValidationError(_("Invalid Email format!"))

    @api.onchange("mobile")
    def _check_mobile(self):
        regex = r"^\+?[0-9]\d{1,14}$"
        for rec in self:
            if rec.mobile and not re.match(regex, rec.mobile):
                raise ValidationError(_("Invalid Mobile number! Must be in E.164 format."))




    def _check_required_documents(self):
        for partner in self:
            missing_docs = partner.auth_document_ids.filtered(
                lambda d: d.required and d.is_active and not d.file
            )
            if missing_docs:
                raise ValidationError(
                    "You must upload all required documents before submission.\n"
                    f"Missing: {', '.join(missing_docs.mapped('document_id.name'))}"
                )

    def _check_required_fields(self):
        if self.state != 'approved':
            required_fields = {
                # 'vat': "TIN",
                'mobile': "Mobile",
                'email': "Email",
                'state_id': "State",
                'country_id': "Country",
                'street': "Address",
            }

            missing = [label for field, label in required_fields.items() if not getattr(self, field)]
            if missing:
                raise UserError(
                    "Please fill the following required fields before submission:\n- %s" %
                    "\n- ".join(missing)
                )
        
                    
    @api.constrains('mobile', 'country_id')
    def _check_mobile_number(self):
        for rec in self:
            mobile = rec.mobile
            country = rec.country_id

            if not mobile or not country or not country.mobile_no_length:
                continue

            
            if not re.fullmatch(r'\d+', mobile):
                raise ValidationError("Invalid mobile number. Only digits are allowed.")

            
            if mobile.startswith('0'):
                raise ValidationError("Mobile number cannot start with 0.")

            
            if len(mobile) != country.mobile_no_length:
                raise ValidationError(
                    f"Mobile number must be {country.mobile_no_length} digits for {country.name}."
                )
                
                
    def unlink(self):
        for rec in self:
            if rec.parent_id:
                raise UserError("You cannot delete child contacts.")
        return super().unlink()
    
    
    @api.constrains('valid_from', 'valid_to')
    def _check_valid_dates(self):
        for rec in self:
            if bool(rec.valid_from) != bool(rec.valid_to):
                raise ValidationError(
                    _("Both 'Valid From' and 'Valid To' must be set together.")
                )
                
            if rec.valid_from and rec.valid_to and rec.valid_to <= rec.valid_from:
                raise ValidationError(
                    _("'Valid To' must be greater than 'Valid From'.")
                )