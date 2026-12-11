from odoo import models, fields, api, _

import re
import base64
import io

from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval

from odoo.exceptions import UserError,ValidationError

class DebtCommitmentLenderGranter(models.Model):
    _name = 'debt.commitment.lender.granter'
    _description =  'Lender/Granter'
    _rec_name = 'entity_reference_id'

    _table = 'lender_granter_staging'

    _inherit = ['mail.thread', 'mail.activity.mixin','debt.commitment.summary.mixin']


    entity_reference_id = fields.Char(required=True,string="Lender/Granter ID", tracking=True)
    legal_name = fields.Char(required=True,string="Legal Name",translate=True,tracking=True,)

    partnership_type = fields.Selection([
        ('LENDER', 'Lender'),
        ('GRANTER', 'Granter')
    ], tracking=True)

    relationship_nature = fields.Selection([
        ('local', 'LOCAL'),
        ('Bilateral', 'BILATERAL'),
        ('Multilateral', 'MULTILATERAL')
    ], tracking=True)

    country_code = fields.Char(translate=True,tracking=True)
    country_id = fields.Many2one('res.country',string="Country", tracking=True)

    currency_id = fields.Many2one('res.currency',string="Currency", tracking=True)

    address_line1 = fields.Char(translate=True,tracking=True)
    address_line2 = fields.Char(translate=True,tracking=True)

    city = fields.Char(translate=True,tracking=True)
    postal_code = fields.Char(tracking=True)

    email = fields.Char(translate=True,tracking=True)
    mobile_number = fields.Char(translate=True,tracking=True)

    telephone = fields.Char(translate=True,tracking=True)
    fax_number = fields.Char(translate=True,tracking=True)

    website = fields.Char(translate=True,tracking=True)

    payment_method = fields.Selection([
        ('SWIFT', 'SWIFT'),
        ('BANK_TRANSFER', 'Bank Transfer')
    ], tracking=True)

    bank_name = fields.Char(translate=True,tracking=True)

    bank_country = fields.Char(translate=True,tracking=True,help="Enter the two-letter country code, e.g., PH for Philippines")

    bank_swift_code = fields.Char(translate=True,tracking=True)

    bank_account_number = fields.Char(translate=True,tracking=True)

    bank_iban_number = fields.Char(translate=True,tracking=True)

    account_currency = fields.Char(string="Account Currency", tracking=True,help="Enter the currency code, e.g., USD ")

    intermediate_bank_country = fields.Char(tracking=True)

    intermediate_bank = fields.Char(translate=True,tracking=True)

    intermediate_bank_swift_code = fields.Char(translate=True,tracking=True)

    timestamp = fields.Datetime(string="Timestamp",related="create_date",store=True,readonly=True,)

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Selected for Processing'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft',tracking=True)

    error_message = fields.Text(tracking=True)

    correlation_id = fields.Char(translate=True,tracking=True)

    audit_log_id = fields.Many2one('audit.log.entry')

    partner_id = fields.Many2one('res.partner',string='Vendor', tracking=True)

    summary_log_ids = fields.One2many(
        "debt.commitment.summary.log",
        "res_id",
        string="Summary Log",
        domain=lambda self: [
            ("res_model", "=", self._name)
        ],
        readonly=True,)
    
    valid_from = fields.Date(
        string="Valid From",
        default=fields.Date.context_today,
        required=True
    )

    valid_to = fields.Date(
        string="Valid To",
        required=True
    )

    tin = fields.Char(string="TIN")

    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')
    

    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user."""
        res = super().default_get(fields_list)
        user = self.env.user

        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    

    @api.constrains('valid_from', 'valid_to')
    def _check_validity_dates(self):
        for record in self:
            if record.valid_from and record.valid_to:
                if record.valid_to < record.valid_from:
                    raise ValidationError(
                        "Valid To must be later than or equal to Valid From."
                    )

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
                "default_model_name": "debt.commitment.lender.granter",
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
            'valid_from':self.valid_from,
            'valid_to':self.valid_to,
            'company_type':'company',
            'vat':self.tin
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

            if 'country_id' in self.env['res.partner.bank']._fields:
                bank_country = False
                if self.bank_country:
                    bank_country = self.env['res.country'].search(
                        [('code', '=', self.bank_country.strip().upper())], limit=1)
                bank_account_vals['country_id'] = (
                    bank_country.id if bank_country
                    else (self.country_id.id if self.country_id else False))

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