import logging

from odoo import models,api

_logger = logging.getLogger(__name__)


class StagingValidationCron(models.Model):
    _name = 'staging.validation.cron'
    _description = 'Staging Validation Cron'

    @api.model
    def _run_all_validations(self):

        _logger.info(
            'Starting staging validation cron'
        )

        self._validate_lenders()
        self._validate_debt_schedules()
        self._validate_disbursements()
        self._validate_payment_requests()
        self._validate_deposit_confirmations()
        self._create_vendor_bill()

        _logger.info(
            'Staging validation cron completed'
        )
    
    def _create_vendor_bill(self):
        records = self.env['payment.request.staging'].search([('state', 'in', ['validated','error'])])

        for rec in records:
            try:
                rec._create_vendor_bill_and_payment()
                
            except Exception as e:

                rec.write({
                    'state': 'error',
                    'error_message': str(e)
                })

    def _validate_lenders(self):

        records = self.env['lender.granter.staging'].search([('state', '=', 'draft')])

        _logger.info('Found %s lender records',len(records))

        for rec in records:
            try:
                rec.action_validate()
                if rec.state == 'validated':
                    rec.action_process()
                    
            except Exception as e:

                _logger.exception(e)
                rec.write({
                    'state': 'failed',
                    'error_message': str(e)
                })
    

    def _validate_debt_schedules(self):
        records = self.env['debt.schedule.staging'].search([('state', '=', 'draft')])

        for rec in records:
            try:
                rec.action_validate()
            except Exception as e:
                rec.write({
                    'state': 'failed',
                    'error_message': str(e)
                })
    

    def _validate_disbursements(self):

        records = self.env[
            'disbursement.schedule.staging'
        ].search([
            ('state', '=', 'draft')
        ])

        for rec in records:

            try:

                rec.action_validate()

            except Exception as e:

                rec.write({
                    'state': 'failed',
                    'error_message': str(e)
                })
    

    def _validate_payment_requests(self):

        records = self.env[
            'payment.request.staging'
        ].search([
            ('state', '=', 'draft')
        ])

        for rec in records:

            try:

                rec.action_validate()

            except Exception as e:

                rec.write({
                    'state': 'failed',
                    'error_message': str(e)
                })

    
    def _validate_deposit_confirmations(self):

        records = self.env[
            'deposit.notification.staging'
        ].search([
            ('state', 'in', ['draft','validated'])
        ])

        for rec in records:

            try:
                if rec.state == 'draft':
                    rec.action_validate()
                if rec.state == 'validated':
                    rec._link_disbursement_schedule()

            except Exception as e:

                rec.write({
                    'state': 'failed',
                    'error_message': str(e)
                })#