import logging

from odoo import models, api

_logger = logging.getLogger(__name__)


class StagingValidationCron(models.Model):
    _name = 'staging.validation.cron'
    _description = 'Staging Validation Cron'

    # ------------------------------------------------------------------
    # ORDER MATTERS:
    #   Lender -> Debt Schedule -> Disbursement -> Deposit (creates commitment)
    #   -> Late schedules -> Payment Request -> Vendor Bill -> Bill lifecycle
    # ------------------------------------------------------------------

    @api.model
    def _run_all_validations(self):
        _logger.info('Starting staging validation cron')

        self._validate_lenders()
        self._validate_debt_schedules()
        self._validate_disbursements()
        self._validate_deposit_notifications()
        self._commit_late_schedules()
        self._validate_payment_requests()
        self._create_vendor_bills()
        #self._sync_bill_lifecycle()

        _logger.info('Staging validation cron completed')

    # ------------------------------------------------------------------
    # Helper: run one record in a savepoint, mark it as error on exception
    # ------------------------------------------------------------------

    def _safe_run(self, rec, func, mark_state=True):
        try:
            with self.env.cr.savepoint():
                func()
        except Exception as e:
            _logger.exception("Error while processing %s(%s)", rec._name, rec.id)
            vals = {'error_message': str(e)}
            if mark_state:
                vals['state'] = 'error'
            rec.write(vals)

    # ------------------------------------------------------------------
    # 1. Lender: validate -> process (creates/updates res.partner)
    # ------------------------------------------------------------------

    def _validate_lenders(self):
        records = self.env['debt.commitment.lender.granter'].search(
            [('state', 'in', ['draft', 'validated', 'error'])])
        _logger.info('Found %s lender records', len(records))

        for rec in records:
            def run(rec=rec):
                if rec.state in ['draft', 'error']:
                    rec.action_validate()
                if rec.state == 'validated':
                    rec.action_process()
            self._safe_run(rec, run)

    # ------------------------------------------------------------------
    # 2. Debt Schedule: validate -> process (NO commitment)
    # ------------------------------------------------------------------

    def _validate_debt_schedules(self):
        records = self.env['debt.commitment.schedule'].search(
            [('state', 'in', ['draft', 'error', 'validated'])])

        for rec in records:
            def run(rec=rec):
                if rec.state in ['draft', 'error']:
                    rec.action_validate()
                if rec.state == 'validated':
                    rec.action_process()
            self._safe_run(rec, run)

    # ------------------------------------------------------------------
    # 3. Disbursement Schedule: validate -> process (NO commitment)
    # ------------------------------------------------------------------

    def _validate_disbursements(self):
        records = self.env['debt.commitment.disbursement.schedule'].search(
            [('state', 'in', ['draft', 'error', 'validated'])])

        for rec in records:
            def run(rec=rec):
                if rec.state in ['draft', 'error']:
                    rec.action_validate()
                if rec.state == 'validated':
                    rec.action_process()
            self._safe_run(rec, run)

    # ------------------------------------------------------------------
    # 4. Deposit Notification: validate -> link disbursement
    #    -> find debt schedule -> CREATE COMMITMENT (inside action_process)
    # ------------------------------------------------------------------

    def _validate_deposit_notifications(self):
        records = self.env['debt.commitment.deposit.notification'].search(
            [('state', 'in', ['draft', 'error', 'validated'])])

        for rec in records:
            def run(rec=rec):
                if rec.state in ['draft', 'error']:
                    rec.action_validate()
                if rec.state == 'validated':
                    rec.action_process()
            self._safe_run(rec, run)

    # ------------------------------------------------------------------
    # 4b. Late schedules: processed schedule, loan already funded,
    #     but no commitment yet -> create it now
    # ------------------------------------------------------------------

    def _commit_late_schedules(self):
        records = self.env['debt.commitment.schedule'].search([
            ('state', '=', 'processed'),
            ('analytic_line_ids', '=', False),
        ])
        for rec in records:
            # state stays 'processed'; only error_message is written on failure
            self._safe_run(rec, rec.action_commit_if_funded, mark_state=False)

    # ------------------------------------------------------------------
    # 5. Payment Request: validate -> find debt schedule
    # ------------------------------------------------------------------

    def _validate_payment_requests(self):
        records = self.env['debt.commitment.payment.request'].search(
            [('state', 'in', ['draft', 'error'])])

        for rec in records:
            self._safe_run(rec, rec.action_validate)

    # ------------------------------------------------------------------
    # 6. Payment Request: check commitment -> create Vendor Bill
    # ------------------------------------------------------------------

    def _create_vendor_bills(self):
        records = self.env['debt.commitment.payment.request'].search(
            [('state', '=', 'validated')])

        for rec in records:
            self._safe_run(rec, rec.action_create_vendor_bill)

    # ------------------------------------------------------------------
    # 7. Bill posted  -> reverse commitment + create obligation
    #    Bill paid    -> reverse obligation
    # ------------------------------------------------------------------

    def _sync_bill_lifecycle(self):
        records = self.env['debt.commitment.payment.request'].search([
            ('state', '=', 'processed'),
            ('vendor_bill_id', '!=', False),
            ('vendor_bill_id.state', '=', 'posted'),
        ])

        for rec in records:
            # keep state 'processed'; only record the message
            self._safe_run(rec, rec.action_sync_bill_lifecycle, mark_state=False)