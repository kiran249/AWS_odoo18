from odoo import models, fields
from odoo.exceptions import ValidationError


class PaymentRequestStaging(models.Model):
    _name = 'payment.request.staging'
    _description = 'Payment Request Staging'

    debt_service_schedule_id = fields.Char()

    loan_reference_number = fields.Char()

    due_date = fields.Date()

    lender_name = fields.Char()

    lender_country = fields.Char()

    lender_address = fields.Char()

    lender_bank_name = fields.Char()

    lender_bank_branch = fields.Char()

    lender_bank_swift_code = fields.Char()

    lender_bank_account_number = fields.Char()

    lender_bank_iban_number = fields.Char()

    currency = fields.Char()

    principal_amount = fields.Monetary()

    interest_amount = fields.Monetary()

    penalty_amount = fields.Monetary()

    total_amount = fields.Monetary()

    currency_id = fields.Many2one('res.currency')

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'Draft'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft')

    error_message = fields.Text()

    debt_schedule_id = fields.Many2one('debt.schedule.staging',string='Debt Schedule')

    vendor_bill_id = fields.Many2one('account.move',string='Vendor Bill')

    payment_id = fields.Many2one('account.payment',string='Payment')

    partner_id = fields.Many2one(
        'res.partner',
        string='Supplier'
    )

    vendor_bill_count = fields.Integer(compute='_compute_counts')

    payment_count = fields.Integer(compute='_compute_counts')

    payment_status = fields.Selection(
        related='vendor_bill_id.payment_state',
        string='Payment Status',
        store=True,
        readonly=True,
    )


    def _compute_counts(self):
        for rec in self:
            rec.vendor_bill_count = 1 if rec.vendor_bill_id else 0
            rec.payment_count = 1 if rec.payment_id else 0


    def action_validate(self):

        for rec in self:

            errors = []

            if not rec.debt_service_schedule_id:
                errors.append(
                    "Schedule ID is required"
                )

            if not rec.loan_reference_number:
                errors.append(
                    "Loan Reference Number is required"
                )

            if not rec.lender_name:
                errors.append(
                    "Creditor Name is required"
                )

            calculated_total = (
                rec.principal_amount +
                rec.interest_amount +
                rec.penalty_amount
            )

            if round(calculated_total, 2) != round(rec.total_amount, 2):

                errors.append(
                    "Total Amount must equal "
                    "Principal + Interest + Penalty"
                )

            if rec.total_amount <= 0:
                errors.append(
                    "Total Amount must be greater than zero"
                )

            if errors:

                rec.write({
                    'state': 'error',
                    'error_message': '\n'.join(errors)
                })

            else:

                rec.write({
                    'state': 'validated',
                    'error_message': False
                })

    def action_process(self):

        self.state = 'processed'

    def action_view_vendor_bill(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Vendor Bill',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.vendor_bill_id.id,
            'target': 'current',
        }


    def action_view_payment(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Payment',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': self.payment_id.id,
            'target': 'current',
        }


    def _create_vendor_bill_and_payment(self):

        self.ensure_one()

        if self.vendor_bill_id:
            return

        # ---------------------------------------------------
        # Find Related Debt Schedule
        # ---------------------------------------------------

        schedule = self.env['debt.schedule.staging'].search([('debt_service_schedule_id', '=', self.debt_service_schedule_id)], limit=1)

        if not schedule:
            raise ValidationError(f'Debt Schedule not found : {self.debt_service_schedule_id}')

        # ---------------------------------------------------
        # Find Lender Staging Record
        # ---------------------------------------------------

        lender = self.env['lender.granter.staging'].search([('legal_name', '=', self.lender_name)], limit=1)

        # ---------------------------------------------------
        # Find Existing Supplier
        # ---------------------------------------------------

        partner = self.env['res.partner'].search([('name', '=', self.lender_name)], limit=1)

        # ---------------------------------------------------
        # Create Supplier If Missing
        # ---------------------------------------------------

        if not partner:
            vals = {
                'name': self.lender_name,
                'supplier_rank': 1,
            }
            if lender:
                vals.update({
                    'street': lender.address_line1,
                    'street2': lender.address_line2,
                    'city': lender.city,
                    'zip': lender.postal_code,
                    'email': lender.email,
                    'phone': lender.telephone,
                    'mobile': lender.mobile_number,
                    'website': lender.website,
                })

            partner = self.env['res.partner'].create(vals)

        self.partner_id = partner.id

        # ---------------------------------------------------
        # Get/Create Debt Repayment Product
        # ---------------------------------------------------

        product = self.env['product.product'].search([('default_code', '=', 'DEBT_REPAYMENT')], limit=1)

        if not product:

            product = self.env[
                'product.product'
            ].create({
                'name': 'Debt Repayment',
                'default_code': 'DEBT_REPAYMENT',
                'type': 'service',
                'purchase_ok': True,
                'sale_ok': False,
            })

        # ---------------------------------------------------
        # Create Vendor Bill
        # ---------------------------------------------------

        partner_bank = partner.bank_ids[:1] if partner.bank_ids else False
        
        existing_bill = self.env[
            'account.move'
        ].search([
            ('move_type', '=', 'in_invoice'),
            ('invoice_origin', '=', self.debt_service_schedule_id),
            ('state', '!=', 'cancel')

        ], limit=1)
        if existing_bill:
                self.write({
                    'vendor_bill_id':existing_bill.id,
                    'state':'processed'
                })
        else:
        
            bill = self.env[
                'account.move'
            ].create({

                'move_type': 'in_invoice',

                'partner_id': partner.id,

                'invoice_date': fields.Date.today(),

                'invoice_origin': self.debt_service_schedule_id,

                'ref': self.loan_reference_number,

                'bank_name':
                        partner_bank.bank_id.name
                        if partner_bank and partner_bank.bank_id
                        else lender.bank_name,
                        
                'bank_code':
                        partner_bank.bank_id.bic
                        if partner_bank and partner_bank.bank_id
                        else lender.bank_swift_code,

                'bank_account_number':
                        partner_bank.acc_number
                        if partner_bank else lender.bank_account_number,

                'invoice_line_ids': [(0, 0, {

                    'product_id': product.id,

                    'name':
                        f'Debt Repayment - {self.debt_service_schedule_id}',

                    'quantity': 1,

                    'price_unit': self.total_amount,

                    'tax_ids': [(6, 0, [])],
                })]
            })



            # ---------------------------------------------------
            # Update Staging Record
            # ---------------------------------------------------

            self.write({

                'vendor_bill_id': bill.id,

            # 'payment_id':payment.id if payment else False,

                'state': 'processed',
                'error_message': False

            })

