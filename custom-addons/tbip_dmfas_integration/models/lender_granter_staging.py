from odoo import models, fields, api

import re
import base64
import io

from odoo.exceptions import UserError,ValidationError

class LenderGranterStaging(models.Model):
    _name = 'lender.granter.staging'
    _description =  'Lender Granter Staging'
    _rec_name = 'entity_reference_id'

    _inherit = ['mail.thread', 'mail.activity.mixin']


    entity_reference_id = fields.Char(required=True,string="Lender/Granter ID")
    legal_name = fields.Char(required=True,strin="Legal Name",translate=True)

    partnership_type = fields.Selection([
        ('LENDER', 'Lender'),
        ('GRANTER', 'Granter')
    ])

    relationship_nature = fields.Selection([
        ('local', 'LOCAL'),
        ('Bilateral', 'BILATERAL'),
        ('Multilateral', 'MULTILATERAL')
    ])

    country_code = fields.Char()
    country_id = fields.Many2one('res.country',string="Country")

    currency_id = fields.Many2one('res.currency',string="Currency")

    address_line1 = fields.Char(translate=True)
    address_line2 = fields.Char(translate=True)

    city = fields.Char(translate=True)
    postal_code = fields.Char()

    email = fields.Char()
    mobile_number = fields.Char()

    telephone = fields.Char()
    fax_number = fields.Char()

    website = fields.Char()

    payment_method = fields.Selection([
        ('SWIFT', 'SWIFT'),
        ('BANK_TRANSFER', 'Bank Transfer')
    ])

    bank_name = fields.Char(translate=True)

    bank_country = fields.Char()

    bank_swift_code = fields.Char()

    bank_account_number = fields.Char()

    bank_iban_number = fields.Char()

    account_currency = fields.Char(string="Account Currency")

    intermediate_bank_country = fields.Char()

    intermediate_bank = fields.Char(translate=True)

    intermediate_bank_swift_code = fields.Char()

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft',tracking=True)

    error_message = fields.Text()

    correlation_id = fields.Char()

    audit_log_id = fields.Many2one('audit.log.entry')

    partner_id = fields.Many2one('res.partner',string='Vendor')

    @api.model_create_multi
    def create(self, vals_list):
        Country = self.env["res.country"]

        for vals in vals_list:
            code = vals.get("country_code")
            if code:
                country = Country.search(
                    [("code", "=", code.strip().upper())],
                    limit=1
                )
                vals["country_id"] = country.id if country else False

        return super().create(vals_list)


    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Lender / Granter",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "lender.granter.staging",
                "default_upload_type": "lender",
            },
        }
    
    def action_download_template(self):
        try:
            import openpyxl
            from openpyxl import Workbook
        except ImportError:
            raise ValidationError(
                _('openpyxl library is required. '
                'Install it with: pip install openpyxl')
            )

        wb = Workbook()
        ws = wb.active
        ws.title = "Lender Grantee Import"

        headers = [
            "Lender/Granter ID",
            "Legal Name",
            "Party Type",
            "Relationship Type",
            "Country Code",
            "Address Line 1",
            "Address Line 2",
            "City",
            "Postal Code",
            "Email",
            "Mobile Number",
            "Telephone",
            "Fax",
            "Website",
            "Preferred Payment Method",
            "Bank Name",
            "Bank Country",
            "Bank SWIFT",
            "Bank Account Number",
            "Bank IBAN",
            "Account Currency",
            "Intermediary Bank Country",
            "Intermediary Bank",
            "Intermediary Bank SWIFT",
            "Timestamp",
            "Import Status",
        ]

        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2

        records = self.search([])

        for rec in records:

            ws.cell(row=row, column=1).value = rec.entity_reference_id or ""
            ws.cell(row=row, column=2).value = rec.legal_name or ""
            ws.cell(row=row, column=3).value = rec.partnership_type or ""
            ws.cell(row=row, column=4).value = rec.relationship_nature or ""
            ws.cell(row=row, column=5).value = rec.country_code or ""
            ws.cell(row=row, column=6).value = rec.address_line1 or ""
            ws.cell(row=row, column=7).value = rec.address_line2 or ""
            ws.cell(row=row, column=8).value = rec.city or ""
            ws.cell(row=row, column=9).value = rec.postal_code or ""
            ws.cell(row=row, column=10).value = rec.email or ""
            ws.cell(row=row, column=11).value = rec.mobile_number or ""
            ws.cell(row=row, column=12).value = rec.telephone or ""
            ws.cell(row=row, column=13).value = rec.fax_number or ""
            ws.cell(row=row, column=14).value = rec.website or ""
            ws.cell(row=row, column=15).value = rec.payment_method or ""
            ws.cell(row=row, column=16).value = rec.bank_name or ""
            ws.cell(row=row, column=17).value = rec.bank_country or ""
            ws.cell(row=row, column=18).value = rec.bank_swift_code or ""
            ws.cell(row=row, column=19).value = rec.bank_account_number or ""
            ws.cell(row=row, column=20).value = rec.bank_iban_number or ""
            ws.cell(row=row, column=21).value = rec.account_currency or ""
            ws.cell(row=row, column=22).value = rec.intermediate_bank_country or ""
            ws.cell(row=row, column=23).value = rec.intermediate_bank or ""
            ws.cell(row=row, column=24).value = rec.intermediate_bank_swift_code or ""

            ws.cell(row=row, column=25).value = (
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                if rec.timestamp else ""
            )

            ws.cell(row=row, column=26).value = ""

            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Lender_Granter_Import_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }
    
    def action_validate(self):

        self.ensure_one()

        errors = []

        if not self.entity_reference_id:
            errors.append('Entity Reference ID is required')

        if not self.legal_name:
            errors.append('Legal Name is required')
        
        
        if errors:
            self.write({
                'state': 'error',
                'error_message':
                    '\n'.join(errors)
            })
            return False

        self.write({
            'state': 'validated',
            'error_message': False
        })

        return True

    
    def action_process(self):

        self.ensure_one()

        supplier = self.env['res.partner'].search([('entity_reference_id', '=', self.entity_reference_id)], limit=1)

        values = {
            'name': self.legal_name,
            'email': self.email,
            'phone': self.telephone,
            'mobile': self.mobile_number,
            'website': self.website,
            'street': self.address_line1,
            'street2': self.address_line2,
            'city': self.city,
            'zip': self.postal_code,
            'supplier_rank': 1,
            'country_code': self.country_code,
            'country_id':self.country_id.id if self.country_id else False,
            'partnership_type':self.partnership_type,
            'is_lending_agencies':True,
        }

        if supplier:
            supplier.write(values)
        else:
            supplier = self.env['res.partner'].create({
                'entity_reference_id': self.entity_reference_id,
                **values
            })
        
        bank = False

        if self.bank_name:

            bank = self.env['res.bank'].search([
                ('name', '=', self.bank_name)
            ], limit=1)

            if not bank:
                bank_vals = {
                    'name': self.bank_name,
                    'bic': self.bank_swift_code or False,
                }

                bank = self.env['res.bank'].create(bank_vals)
        
        currency = False

        if self.account_currency:

            currency = self.env['res.currency'].search([
                ('name', '=', self.account_currency)
            ], limit=1)

        if self.bank_account_number:

            partner_bank = self.env[
                'res.partner.bank'
            ].search([('partner_id', '=', supplier.id),('acc_number', '=', self.bank_account_number)], limit=1)

            bank_account_vals = {

                'partner_id':supplier.id,

                'bank_id':bank.id if bank else False,

                'acc_number':self.bank_account_number,

                'acc_holder_name':supplier.name,

                'currency_id':currency.id if currency else False,
            }

            if self.bank_iban_number:
                bank_account_vals.update({
                    'sanitized_acc_number':
                        self.bank_iban_number
                })

            if partner_bank:
                partner_bank.write(bank_account_vals)
            else:
                self.env['res.partner.bank'].create(bank_account_vals)

        self.write({
            'partner_id': supplier.id,
            'state': 'processed'
        })

        return True