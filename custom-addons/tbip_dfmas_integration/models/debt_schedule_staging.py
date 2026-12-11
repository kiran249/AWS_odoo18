from odoo import models, fields

class Wso2DebtScheduleStaging(models.Model):
    _name = 'debt.schedule.staging'
    _description = 'Debt Schedule Staging'

    debt_service_schedule_id = fields.Char(required=True,string="Schedule ID")

    loan_reference_number = fields.Char(required=True,string="Contract ID")

    due_date = fields.Date()

    expected_repayment_date = fields.Date()

    currency = fields.Char()

    due_principal_amount = fields.Monetary()

    due_interest_amount = fields.Monetary()

    due_penalty_amount = fields.Monetary()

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

    correlation_id = fields.Char()

    audit_log_id = fields.Many2one('audit.log.entry')

    payment_request_ids = fields.One2many(
        'payment.request.staging',
        'debt_schedule_id'
    )


    def action_validate(self):

        for rec in self:
            errors = []

            if not rec.debt_service_schedule_id:
                errors.append("Schedule ID is required")

            if not rec.loan_reference_number:
                errors.append("Loan Reference Number is required")

            if not rec.due_date:
                errors.append("Due Date is required")

            duplicate = self.search([
                ('debt_service_schedule_id',
                '=',
                rec.debt_service_schedule_id),
                ('id', '!=', rec.id),
                ('state', 'in', ['validated', 'processed'])
            ])

            if duplicate:
                errors.append(
                    f"Schedule ID {rec.debt_service_schedule_id} already exists"
                )

            if rec.due_principal_amount < 0:
                errors.append(
                    "Principal Amount cannot be negative"
                )

            if rec.due_interest_amount < 0:
                errors.append(
                    "Interest Amount cannot be negative"
                )

            if rec.due_penalty_amount < 0:
                errors.append(
                    "Penalty Amount cannot be negative"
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