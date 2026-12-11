import logging
import time
import uuid

import requests
from odoo import _
from odoo.exceptions import UserError

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)


class AsycudaService:
    """
    Handles outbound communication from IFMIS/Odoo to ASYCUDA: currently
    just the Refund Payment Confirmation call (IFMIS -> ASYCUDA).

    Mirrors TaxRISService's structure, but ASYCUDA's documented response
    shape is simpler than TaxRIS's - {"status": "SUCCESS"/"FAILED", ...}
    rather than a Result.CD allow-list - so success detection here just
    checks HTTP 200 + status == "SUCCESS", no configurable code list
    needed.
    """

    def __init__(self, env):
        self.env = env

    def _get_configuration(self):
        configuration = self.env["integration.configuration"].search(
            [("code", "=", "asycuda"), ("active", "=", True)], limit=1
        )
        if not configuration:
            raise UserError(
                _(
                    "No active ASYCUDA integration configuration was found.\n\n"
                    "Please create an Integration Configuration with:\n"
                    "Code = asycuda"
                )
            )
        return configuration

    def _get_access_token(self, configuration):
        try:
            return configuration.get_access_token()
        except UserError:
            raise
        except Exception as error:
            _logger.exception("Error while obtaining ASYCUDA access token")
            raise UserError(_("Unable to obtain the ASYCUDA access token.\n\n%s") % error)

    def _get_refund_confirmation_url(self, configuration):
        if not configuration.asycuda_refund_confirmation_path:
            raise UserError(
                _(
                    "ASYCUDA refund confirmation path is not configured.\n\n"
                    "Set 'Refund Confirmation Resource Path (ASYCUDA)' on "
                    "the 'asycuda' Integration Configuration record."
                )
            )
        return configuration.base_url.rstrip("/") + configuration.asycuda_refund_confirmation_path

    def _prepare_refund_confirmation_payload(self, receipt):
        """Per the design document's Refund Payment Confirmation sample
        payload: tin_number, payment_reference_number, collection_date,
        currency, amount, timestamp."""
        if not receipt.payment_reference_number:
            raise UserError(_("ASYCUDA refund confirmation failed.\n\nPayment Reference Number is missing."))
        if not receipt.date:
            raise UserError(_("ASYCUDA refund confirmation failed.\n\nCollection date is missing."))
        if not receipt.amount or receipt.amount <= 0:
            raise UserError(_("ASYCUDA refund confirmation failed.\n\nAmount must be greater than zero."))

        return {
            "tin_number": receipt.tin,
            "payment_reference_number": receipt.payment_reference_number,
            "collection_date": receipt.date.strftime("%Y-%m-%d"),
            "currency": receipt.currency,
            "amount": float(receipt.amount),
            "timestamp": self._now_iso(),
        }

    def submit_refund_confirmation(self, receipt):
        """Submit one approved ASYCUDA refund to the ASYCUDA Refund
        Payment Confirmation endpoint. Returns a dict with 'success',
        'message', 'request', 'response', 'http_status' - same shape
        style as TaxRISService.submit_payment()."""
        configuration = self._get_configuration()
        access_token = self._get_access_token(configuration)
        payload = self._prepare_refund_confirmation_payload(receipt)

        trace_id = receipt.asycuda_trace_id or str(uuid.uuid4())
        url = self._get_refund_confirmation_url(configuration)

        headers = {
            "Authorization": "Bearer %s" % access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Idempotency-Key": "refund-confirm-%s" % receipt.id,
            "Correlation-ID": trace_id,
        }
        timeout = configuration.timeout_seconds or 30

        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="asycuda",
            direction="outbound",
            api_name="Refund Payment Confirmation",
            endpoint=url,
            http_method="POST",
            request_headers=headers,
            request_payload=payload,
            trace_id=trace_id,
            model_name="revenue.receipt",
            record_id=receipt.id,
        )

        _logger.info("Submitting ASYCUDA refund confirmation for %s. URL=%s", receipt.name, url)

        try:
            response = requests.post(
                url, headers=headers, json=payload, timeout=timeout, verify=configuration.ssl_verify,
            )
        except requests.exceptions.Timeout as error:
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(error))
            raise UserError(_("ASYCUDA refund confirmation timed out.\n\nReceipt: %s\nError: %s") % (receipt.name, error))
        except requests.exceptions.ConnectionError as error:
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(error))
            raise UserError(_("Unable to connect to ASYCUDA.\n\nReceipt: %s\nError: %s") % (receipt.name, error))
        except Exception as error:
            ApiAuditService.complete(audit_log, start_time, 500, error_message=str(error))
            raise UserError(_("Unexpected error while communicating with ASYCUDA.\n\n%s") % error)

        response_data = self._parse_response(response)
        response_text = response.text or ""
        _logger.info("ASYCUDA refund confirmation response status=%s body=%s", response.status_code, response_text)

        if 500 <= response.status_code <= 599:
            ApiAuditService.complete(audit_log, start_time, response.status_code, response_payload=response_data, error_message="ASYCUDA server error")
            return {
                "success": False, "message": "ASYCUDA server error (HTTP %s)" % response.status_code,
                "request": payload, "response": response_data, "http_status": response.status_code,
            }

        if 400 <= response.status_code <= 499:
            message = response_data.get("message") or response_text
            ApiAuditService.complete(audit_log, start_time, response.status_code, response_payload=response_data, error_message=message)
            return {
                "success": False, "message": message,
                "request": payload, "response": response_data, "http_status": response.status_code,
            }

        # HTTP 200 - success determined by the documented response shape:
        # {"status": "SUCCESS", ...}
        is_success = response_data.get("status") == "SUCCESS"
        message = response_data.get("message", "")

        ApiAuditService.complete(
            audit_log, start_time, 200, response_payload=response_data,
            error_message=None if is_success else ("ASYCUDA returned status != SUCCESS: %s" % message),
        )
        return {
            "success": is_success, "message": message,
            "request": payload, "response": response_data, "http_status": response.status_code,
        }

    @staticmethod
    def _parse_response(response):
        try:
            return response.json()
        except ValueError:
            return {"raw_response": response.text or ""}

    @staticmethod
    def _now_iso():
        from odoo import fields as odoo_fields
        return odoo_fields.Datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")