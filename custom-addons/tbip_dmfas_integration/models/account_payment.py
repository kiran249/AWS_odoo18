from odoo import models, fields, _

import json
import requests
from datetime import datetime
from odoo.exceptions import UserError

import logging

_logger = logging.getLogger(__name__)

class AccountPayment(models.Model):
    _inherit = "account.payment"

    dmfas_sync_state = fields.Selection([
        ("pending", "Pending"),
        ("sent", "Sent"),
        ("failed", "Failed"),
    ], default="pending")

    dmfas_response = fields.Text()

    dmfas_sent_date = fields.Datetime()

        
    def send_payment_confirmation(self, debt_bills=None):
        """
        Send Payment Confirmation to DMFAS through WSO2.
        """

        self.ensure_one()

        if debt_bills is None:
            debt_bills = self.reconciled_bill_ids

        if not debt_bills:
            return False

        config = self.env["integration.configuration"].search([("code", "=", "DMFAS")],limit=1)

        if not config:
            raise UserError(_("Integration Configuration ""not found."))

        token = config.get_access_token()

        headers = {
            "Authorization": (f"Bearer {token}"),
            "Content-Type": ("application/json"),}

        url = (config.base_url.rstrip("/")+ "/api/v1/ifmis/payments/confirmations")

        confirmations = []

        debt_bills = debt_bills.filtered(lambda bill:bill.move_type == "in_invoice" and bill.is_debt)

        for bill in debt_bills:

            schedule = bill.debt_schedule_id

            if not schedule:
                continue

            principal = 0.0
            interest = 0.0
            penalty = 0.0

            for line in bill.invoice_line_ids:

                if (
                    schedule.principal_account_id and line.debt_account_id == schedule.principal_account_id):
                    principal += (line.price_subtotal)

                elif (
                    schedule.interest_account_id and line.debt_account_id == schedule.interest_account_id):
                    interest += (line.price_subtotal)

                elif (
                    schedule.penalty_account_id and line.debt_account_id == schedule.penalty_account_id):
                    penalty += (line.price_subtotal)

            confirmations.append(
                {
                    "schedule_id": (schedule.debt_service_schedule_id),

                    "loan_reference_number": (schedule.loan_reference_number),

                    "payment_voucher_number": (self.name),

                    "payment_voucher_date": (str(self.date)),

                    "payment_date": (str(self.date)),

                    "paid_currency": (self.currency_id.name),

                    "principal_amount": (principal),

                    "interest_amount": (interest),

                    "penalty_amount": (penalty),

                    "total_amount": (principal + interest + penalty),

                    "value_date": (str(self.date)),

                    "payment_status": ("Executed"),

                    "timestamp": (
                        datetime.utcnow().strftime(
                            "%Y-%m-%dT%H:%M:%SZ")),
                }
            )

        if not confirmations:
            return False

        payload = {"confirmations": confirmations}

        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=config.timeout_seconds,
            verify=False,
        )

        if response.status_code not in [200, 201]:
            self.write(
                {
                    "dmfas_sync_state": ("failed"),
                    "dmfas_response": (response.text),
                }
            )
            raise UserError(_("DMFAS Payment ""Confirmation Failed\n\n%s")% response.text)

        self.write(
            {
                "dmfas_sync_state": ("sent"),
                "dmfas_response": (response.text),
                "dmfas_sent_date": (fields.Datetime.now()),
            }
        )

        try:
            return response.json()

        except ValueError:
            return {
                "status": "success",
                "response": response.text,
            }