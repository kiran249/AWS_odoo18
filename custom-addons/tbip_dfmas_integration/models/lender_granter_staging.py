from odoo import models, fields

import re


class LenderGranterStaging(models.Model):
    _name = 'lender.granter.staging'
    _description =  'Lender Granter Staging'

    entity_reference_id = fields.Char(required=True,string="Lender_Granter_ID")
    legal_name = fields.Char(required=True)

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

    address_line1 = fields.Char()
    address_line2 = fields.Char()

    city = fields.Char()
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

    bank_name = fields.Char()

    bank_country = fields.Char()

    bank_swift_code = fields.Char()

    bank_account_number = fields.Char()

    bank_iban_number = fields.Char()

    account_currency = fields.Char()

    intermediate_bank_country = fields.Char()

    intermediate_bank = fields.Char()

    intermediate_bank_swift_code = fields.Char()

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'Draft'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft')

    error_message = fields.Text()

    correlation_id = fields.Char()

    audit_log_id = fields.Many2one('audit.log.entry')

    partner_id = fields.Many2one('res.partner',string='Supplier')



    def action_validate(self):

        self.ensure_one()

        errors = []

        if not self.entity_reference_id:
            errors.append(
                'Entity Reference ID is required'
            )

        if not self.legal_name:
            errors.append(
            'Legal Name is required'
            )
        

        email_pattern = (
           r'^[A-Za-z0-9._%+-]+'
           r'@[A-Za-z0-9.-]+'
           r'\.[A-Za-z]{2,}$'
        )

        if self.email:

            if not re.match(
                email_pattern,
                self.email
            ):

                errors.append(
                   'Invalid Email Format'
                )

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

        supplier = self.env['res.partner'].search([
            ('entity_reference_id', '=', self.entity_reference_id)
        ], limit=1)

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
            'country_code': self.country_code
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