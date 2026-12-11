from odoo import models, fields

class DisbursementScheduleStaging(models.Model):
    _name = 'disbursement.schedule.staging'
    _description = 'Disbursement Schedule Staging'

    disbursement_source = fields.Selection([
        ('LOAN', 'Loan'),
        ('GRANT', 'Grant')
    ],string="Source Type")

    source_reference_number = fields.Char(string="Source Ref No")

    disbursement_ref_number = fields.Char(string="Disbursement_ID")

    disbursement_sequence = fields.Integer(string="Disbursement_Seq")

    disbursement_year = fields.Integer(string="Disbursement_Year")

    disbursement_month = fields.Char(string="Disbursement_Month")

    disbursement_currency = fields.Char()

    disbursement_amount = fields.Monetary()

    currency_id = fields.Many2one(
        'res.currency'
    )

    time_stamp = fields.Datetime()

    state = fields.Selection([
        ('draft', 'Draft'),
        ('validated', 'Validated'),
        ('processed', 'Processed'),
        ('error', 'Error')
    ], default='draft')

    error_message = fields.Text()

    deposit_notification_ids = fields.One2many('deposit.notification.staging','disbursement_schedule_id',string='Deposit Notifications')

    deposit_notification_count = fields.Integer(compute='_compute_deposit_notification_count')


    def _compute_deposit_notification_count(self):
        for rec in self:
            rec.deposit_notification_count = len(
                rec.deposit_notification_ids
            )

    def action_view_deposit_notifications(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Deposit Notifications',
            'res_model': 'deposit.notification.staging',
            'view_mode': 'list,form',
            'domain': [
                ('disbursement_schedule_id', '=', self.id)
            ],
            'target': 'current',
        }

    def action_validate(self):

        for rec in self:

            errors = []

            if not rec.disbursement_source:
                errors.append(
                    "Disbursement Source is required"
                )

            if rec.disbursement_source not in [
                'LOAN',
                'GRANT'
            ]:
                errors.append(
                    "Disbursement Source must be LOAN or GRANT"
                )

            if not rec.source_reference_number:
                errors.append(
                    "Source Reference Number required"
                )

            if not rec.disbursement_ref_number:
                errors.append(
                    "Disbursement Reference Number required"
                )

            if rec.disbursement_amount <= 0:
                errors.append(
                    "Amount must be greater than zero"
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