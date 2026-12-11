import logging

from odoo import models,api,fields

_logger = logging.getLogger(__name__)


import logging
import requests

from odoo import models

_logger = logging.getLogger(__name__)


class PaymentConfirmation(models.AbstractModel):
    _name = "payment.confirmation"

    def send_payment_confirmation(self, payment_request):
        """
        Send Payment Confirmation to DMFAS through WSO2.
        """

        config = self.env['integration.configuration'].search(
            [('code', '=', 'DMFAS')],
            limit=1
        )

        if not config:
            raise Exception("DMFAS Integration Configuration not found.")

        token = config.get_valid_token()

        payload = {
            "confirmations": [
                {
                    "schedule_id": payment_request.debt_service_schedule_id,

                    "loan_reference_number":
                    payment_request.loan_reference_number,

                    "payment_voucher_number":
                    payment_request.vendor_bill_id.name,

                    "payment_voucher_date":
                    str(payment_request.vendor_bill_id.invoice_date),

                    "payment_date":
                    str(payment_request.payment_date),

                    "paid_currency":
                    payment_request.currency_id.name,

                    "principal_amount":
                    payment_request.principal_amount,

                    "interest_amount":
                    payment_request.interest_amount,

                    "penalty_amount":
                    payment_request.penalty_amount,

                    "total_amount":
                    payment_request.total_amount,

                    "value_date":
                    str(payment_request.payment_date),

                    "payment_status":
                    "Executed",

                    "timestamp":
                    fields.Datetime.now().strftime(
                        "%Y-%m-%dT%H:%M:%SZ"
                    )
                }
            ]
        }

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

        response = requests.post(
            config.payment_confirmation_endpoint,
            json=payload,
            headers=headers,
            timeout=config.timeout_seconds or 30
        )

        if response.status_code not in [200, 201]:
            raise Exception(
                f"DMFAS Error : {response.status_code}\n{response.text}"
            )

        _logger.info("Payment Confirmation sent successfully.")

        return response.json()