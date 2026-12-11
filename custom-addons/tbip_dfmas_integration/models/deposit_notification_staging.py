from odoo import models, fields

class DepositNotificationStaging(models.Model):
    _name = 'deposit.notification.staging'
    _description = 'Deposit Notification Staging'

    disbursement_source = fields.Selection([
        ('LOAN', 'Loan'),
        ('GRANT', 'Grant')
    ])

    source_reference_number = fields.Char()

    disbursement_ref_number = fields.Char()

    disbursement_seq = fields.Integer()

    deposit_bank_account = fields.Char()

    bank_deposit_reference = fields.Char()

    deposit_date = fields.Date()

    deposit_currency = fields.Char()

    deposit_amount = fields.Monetary()

    currency_id = fields.Many2one(
        'res.currency'
    )

    timestamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'Draft'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft')

    error_message = fields.Text()

    disbursement_schedule_id = fields.Many2one('disbursement.schedule.staging',string='Disbursement Schedule')



    def action_validate(self):

        for rec in self:

            errors = []

            if not rec.disbursement_ref_number:
                errors.append(
                    "Disbursement Reference Number required"
                )

            if not rec.deposit_bank_account:
                errors.append(
                    "Deposit Bank Account required"
                )

            if not rec.deposit_date:
                errors.append(
                    "Deposit Date required"
                )

            if rec.deposit_amount <= 0:
                errors.append(
                    "Deposit Amount must be greater than zero"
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
            


    def _link_disbursement_schedule(self):

        for rec in self:
            disbursement = self.env['disbursement.schedule.staging'].search([('source_reference_number', '=', rec.source_reference_number),
                                                                            ('disbursement_sequence', '=', rec.disbursement_seq)
                                                                        ], limit=1)
            if disbursement:

                rec.disbursement_schedule_id = disbursement.id
            
                

    def action_process(self):

        self.state = 'processed'