import json
import logging
import time
import uuid

import requests
from odoo import _
from odoo.exceptions import UserError

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)

# Codes that are not "IFMIS" / "CASH" / any other guessed label - per
# the Outbound Consumption Guide Section 5.1: "Do not use labels such
# as 'IFMIS' or 'CASH' unless TaxRIS explicitly confirms them as valid
# codes." Submission is blocked if the configured RECT_ORG is still one
# of these, until a real TaxRIS-confirmed code is set.
UNCONFIRMED_RECT_ORG_PLACEHOLDERS = {"", "IFMIS", "CASH", False, None}

# ----------------------------------------------------------------------
# DEV / TEST ONLY. While True, Collection Confirmation sends the fixed
# payload below for EVERY receipt instead of the receipt's real data.
# Set to False once TaxRIS confirms the valid RECT_ORG / PAY_MTD codes
# and you have a real test barcode - then the receipt's own data is used.
# ----------------------------------------------------------------------
USE_TEST_COLLECTION_PAYLOAD = True
TEST_COLLECTION_PAYLOAD = {
    "BARCD": "123456789012",
    "RECT_ORG": "FB",
    "TRY_RECT_NO": "IFMIS-FB-2025-000001",
    "RECT_DD": "20261001",
    "PAY_MTD": "FACEBOOK",
    "PAY_AMT": 2500000,
}


class TaxRISService:
    """
    Handles outbound communication from IFMIS/Odoo to TaxRIS (Mode B):
    Bill Inquiry and Collection Confirmation.

    Built against: IFMIS-TaxRIS Outbound API Consumption Guide v1.0.

    1. HASH_KEY is NEVER sent by IFMIS (WSO2 Micro Integrator injects it).
    2. OAuth2 tokens carry explicit scopes (taxris.bill.read / taxris.collection.write).
    3. HTTP 400/401/403 are real errors, not TaxRIS business rejections.
       A business rejection (Result.CD) can only arrive on an HTTP 200.
    4. Sensitive headers are masked by ApiAuditService before storage.

    Every outbound HTTP call is wrapped with ApiAuditService.start()/complete().
    """

    def __init__(self, env):
        self.env = env

    # ================================================================
    # RESPONSE HELPERS (used by the Bill Inquiry wizard)
    # ================================================================

    @staticmethod
    def extract_result(response_data):
        """The Result / WorkResult block of a TaxRIS response."""
        data = response_data or {}
        return data.get("Result") or data.get("WorkResult") or {}

    @staticmethod
    def extract_bills(response_data):
        """TaxBill as a LIST of bill dicts. A TIN inquiry can return several
        bills (Section 4.5 note); a barcode inquiry returns one."""
        raw = (response_data or {}).get("TaxBill") or []
        if isinstance(raw, dict):
            return [raw]
        if isinstance(raw, list):
            return [bill for bill in raw if isinstance(bill, dict)]
        return []

    # ================================================================
    # GET TAXRIS CONFIGURATION
    # ================================================================

    def _get_configuration(self):
        configuration = self.env["integration.configuration"].search(
            [("code", "=", "taxris"), ("active", "=", True)], limit=1,
        )
        if not configuration:
            raise UserError(
                _(
                    "No active TaxRIS integration configuration was found.\n\n"
                    "Please create an Integration Configuration with:\n"
                    "Code = taxris"
                )
            )
        return configuration

    # ================================================================
    # GET ACCESS TOKEN
    #
    # Scope resolution happens inside
    # integration.configuration._get_oauth_scope() (code == 'taxris'
    # combines bill_inquiry_scope and collection_confirmation_scope).
    # ================================================================

    def _get_access_token(self, configuration):
        try:
            return configuration.get_access_token()
        except UserError:
            raise
        except Exception as error:
            _logger.exception("Error while obtaining TaxRIS access token")
            raise UserError(_("Unable to obtain the TaxRIS access token.\n\n%s") % error)

    # ================================================================
    # SUCCESS CODE CHECK
    #
    # CONFIRMED by Section 5.4: Result.CD "000" = Success. Kept as a
    # configurable allow-list (success_result_codes).
    # ================================================================

    def _is_success_code(self, result_code, configuration):
        if not result_code:
            return False
        allowed = [code.strip() for code in (configuration.success_result_codes or "").split(",") if code.strip()]
        return str(result_code).strip() in allowed

    # ================================================================
    # REDACT HEADERS BEFORE AUDIT/LOGGING
    # ================================================================

    @staticmethod
    def _redact_headers(headers):
        redacted = dict(headers)
        if "Authorization" in redacted:
            redacted["Authorization"] = "Bearer ***redacted***"
        return redacted

    # ================================================================
    # BILL INQUIRY (Section 4 / 8.2.3, 8.7)
    # ================================================================

    def _get_bill_inquiry_url(self, configuration):
        if not configuration.bill_inquiry_path:
            raise UserError(
                _(
                    "TaxRIS bill inquiry path is not configured. Set "
                    "'Bill Inquiry Resource Path' on the 'taxris' "
                    "Integration Configuration record (confirmed value: "
                    "/api/v1/foreign-cash/bill-inquiry)."
                )
            )
        return configuration.base_url.rstrip("/") + configuration.bill_inquiry_path

    def inquire_bill(self, barcd=None, tin=None, trace_id=None, receipt=None):
        """
        Section 4: ask TaxRIS for bill details before accepting a
        foreign/cash payment. Exactly one of barcd or tin must be given.
        Returns the parsed JSON response on success. Raises UserError
        on any failure.
        """
        if bool(barcd) == bool(tin):
            raise UserError(
                _("Bill inquiry failed.\n\nProvide exactly one of Barcode or TIN, not both or neither.")
            )

        identifier = barcd or tin
        if not identifier or not identifier.strip():
            raise UserError(_("Bill inquiry failed.\n\nIdentifier cannot be blank."))

        configuration = self._get_configuration()
        access_token = self._get_access_token(configuration)

        # HASH_KEY intentionally NOT included - WSO2 injects it internally.
        payload = {}
        if barcd:
            payload["BARCD"] = barcd
        else:
            payload["TIN"] = tin

        url = self._get_bill_inquiry_url(configuration)
        trace_id = trace_id or str(uuid.uuid4())

        headers = {
            "Authorization": "Bearer %s" % access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Correlation-ID": trace_id,
        }

        timeout = configuration.timeout_seconds or 30

        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="taxris",
            direction="outbound",
            api_name="Bill Inquiry",
            endpoint=url,
            http_method="POST",
            request_headers=self._redact_headers(headers),
            request_payload=payload,
            trace_id=trace_id,
            model_name="revenue.receipt",
            record_id=receipt.id if receipt else None,
        )

        _logger.info("TaxRIS bill inquiry request. URL=%s payload=%s", url, payload)

        try:
            response = requests.post(
                url, headers=headers, json=payload, timeout=timeout, verify=configuration.ssl_verify,
            )
        except requests.exceptions.Timeout as error:
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(error))
            raise UserError(_("TaxRIS bill inquiry timed out.\n\nError: %s") % error)
        except requests.exceptions.ConnectionError as error:
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(error))
            raise UserError(_("Unable to connect to TaxRIS for bill inquiry.\n\nError: %s") % error)
        except Exception as error:
            ApiAuditService.complete(audit_log, start_time, 500, error_message=str(error))
            raise UserError(_("Unexpected error during bill inquiry.\n\n%s") % error)

        response_text = response.text or ""
        _logger.info("TaxRIS bill inquiry response status=%s body=%s", response.status_code, response_text)
        response_data = self._parse_response(response)

        # --- Section 7: HTTP status layer, handled BEFORE any Result.CD check ---
        status_error = self._raise_for_http_status(
            response, response_data, response_text, audit_log, start_time, context="Bill inquiry",
        )
        if status_error:
            raise status_error

        result = response_data.get("Result") or response_data.get("WorkResult") or {}
        result_code = result.get("CD") or response_data.get("CD") or ""

        if not self._is_success_code(result_code, configuration):
            ApiAuditService.complete(
                audit_log, start_time, 200, response_payload=response_data,
                error_message=("TaxRIS business error: %s" % (result.get("MSG") or result_code)),
            )
            raise UserError(_("TaxRIS could not find or validate this bill.\n\nResult: %s") % (result.get("MSG") or response_data))

        ApiAuditService.complete(audit_log, start_time, 200, response_payload=response_data)
        return response_data

    # ================================================================
    # BUILD COLLECTION CONFIRMATION PAYLOAD (Section 5 / 8.8.1)
    #
    # Mandatory fields per Section 5.1: BARCD, RECT_ORG, TRY_RECT_NO,
    # RECT_DD, PAY_MTD, PAY_AMT. HASH_KEY is deliberately absent.
    # ================================================================

    def _prepare_payment_payload(self, receipt, configuration):

        barcode = receipt.taxris_bill_barcode
        if not barcode:
            raise UserError(
                _(
                    "TaxRIS submission failed.\n\n"
                    "Receipt ID / Barcode is missing. This should come "
                    "from a successful Bill Inquiry (Step F1/F2)."
                )
            )

        rect_org = receipt.taxris_rect_org
        if rect_org in UNCONFIRMED_RECT_ORG_PLACEHOLDERS:
            raise UserError(
                _(
                    "TaxRIS submission failed.\n\n"
                    "RECT_ORG is not set to a TaxRIS-confirmed value. "
                    "The Outbound Consumption Guide (Section 5.1) "
                    "explicitly warns against using placeholder labels "
                    "like 'IFMIS' or 'CASH' - set the real 2-character "
                    "agency code TaxRIS has confirmed, on the receipt's "
                    "'Collection Agency/Channel Code (RECT_ORG)' field."
                )
            )
        if len(rect_org) != 2:
            _logger.warning(
                "RECT_ORG %r is not 2 characters - Section 5.1 defines "
                "it as String(2). Double-check the confirmed value "
                "before this goes to TaxRIS.", rect_org,
            )

        if not receipt.taxris_bill_try_rect_no:
            raise UserError(_("TaxRIS submission failed.\n\nTaxRIS TRY Receipt Number is missing."))
        if not receipt.date:
            raise UserError(_("TaxRIS submission failed.\n\nReceipt Date is missing."))
        if not receipt.amount or receipt.amount <= 0:
            raise UserError(_("TaxRIS submission failed.\n\nPayment amount must be greater than zero."))

        payment_method = receipt.payment_method or receipt.payment_mode_id.payment_category
        if not payment_method:
            raise UserError(_("TaxRIS submission failed.\n\nPayment Method is missing."))
        if len(payment_method) != 3:
            _logger.warning(
                "PAY_MTD %r is not 3 characters - Section 5.1 defines "
                "it as String(3). TaxRIS has not yet confirmed valid "
                "PAY_MTD values (Section 8 onboarding checklist) - "
                "double-check this before relying on it.", payment_method,
            )

        return {
            "BARCD": barcode,
            "RECT_ORG": rect_org,
            "TRY_RECT_NO": receipt.taxris_bill_try_rect_no,
            "RECT_DD": receipt.date.strftime("%Y%m%d"),
            "PAY_MTD": payment_method,
            "PAY_AMT": str(int(receipt.amount)),
        }

    def _get_payment_url(self, configuration):
        if not configuration.collection_confirmation_path:
            raise UserError(
                _(
                    "TaxRIS collection confirmation path is not "
                    "configured. Set 'Collection Confirmation Resource "
                    "Path' on the 'taxris' Integration Configuration "
                    "record (confirmed value: "
                    "/api/v1/foreign-cash/collection-confirmations)."
                )
            )
        return configuration.base_url.rstrip("/") + configuration.collection_confirmation_path

    # ================================================================
    # SUBMIT PAYMENT / COLLECTION CONFIRMATION (Section 5)
    # ================================================================

    def submit_payment(self, receipt):
        """Submit one approved revenue receipt to TaxRIS as a Collection
        Confirmation. Returns a dict with success/status/result_code/
        result_message/response/http_status."""
        configuration = self._get_configuration()
        access_token = self._get_access_token(configuration)
        payload = self._prepare_payment_payload(receipt, configuration)

        trace_id = receipt.taxris_trace_id or str(uuid.uuid4())
        url = self._get_payment_url(configuration)

        headers = {
            "Authorization": "Bearer %s" % access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Correlation-ID": trace_id,
        }
        timeout = configuration.timeout_seconds or 30

        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="taxris",
            direction="outbound",
            api_name="Collection Confirmation",
            endpoint=url,
            http_method="POST",
            request_headers=self._redact_headers(headers),
            request_payload=payload,
            trace_id=trace_id,
            model_name="revenue.receipt",
            record_id=receipt.id,
        )

        _logger.info("Submitting revenue receipt %s to TaxRIS. URL=%s", receipt.name, url)
        _logger.info("TaxRIS payment request payload: %s", payload)

        try:
            response = requests.post(
                url, headers=headers, json=payload, timeout=timeout, verify=configuration.ssl_verify,
            )
        except requests.exceptions.Timeout as error:
            _logger.exception("TaxRIS request timed out for receipt %s", receipt.name)
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(error))
            raise UserError(_("TaxRIS request timed out.\n\nReceipt: %s\nError: %s") % (receipt.name, error))
        except requests.exceptions.ConnectionError as error:
            _logger.exception("Unable to connect to TaxRIS for receipt %s", receipt.name)
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(error))
            raise UserError(_("Unable to connect to TaxRIS.\n\nReceipt: %s\nError: %s") % (receipt.name, error))
        except Exception as error:
            _logger.exception("Unexpected error while calling TaxRIS")
            ApiAuditService.complete(audit_log, start_time, 500, error_message=str(error))
            raise UserError(_("Unexpected error while communicating with TaxRIS.\n\n%s") % error)

        response_text = response.text or ""
        _logger.info("TaxRIS response status=%s body=%s", response.status_code, response_text)
        response_data = self._parse_response(response)

        # --- Section 7: HTTP status layer, handled BEFORE any Result.CD check ---
        status_error = self._raise_for_http_status(
            response, response_data, response_text, audit_log, start_time, context="Collection confirmation",
        )
        if status_error:
            raise status_error

        result = response_data.get("Result") or {}
        result_code = result.get("CD") or response_data.get("CD") or ""
        result_message = result.get("MSG") or result.get("MESSAGE") or response_data.get("message") or ""

        if self._is_success_code(result_code, configuration):
            ApiAuditService.complete(audit_log, start_time, 200, response_payload=response_data)
            return {
                "success": True, "status": "recorded", "result_code": result_code,
                "result_message": result_message, "response": response_data, "http_status": 200,
            }

        # HTTP 200 but Result.CD indicates a real TaxRIS business
        # rejection (e.g. 203 "already processed", 206 "amount mismatch").
        ApiAuditService.complete(
            audit_log, start_time, 200, response_payload=response_data,
            error_message="TaxRIS business rejection, Result.CD=%s" % result_code,
        )
        return {
            "success": False, "status": "rejected", "result_code": result_code,
            "result_message": result_message or (
                "TaxRIS returned Result.CD=%s (see Section 5.4 for the "
                "meaning of this code)." % result_code
            ),
            "response": response_data, "http_status": 200,
        }

    # ================================================================
    # HTTP STATUS HANDLING (Section 7)
    #
    #   200 -> not an error at this layer; inspect Result.CD separately
    #   400 -> our request was malformed - a real bug to fix, not retry
    #   401 -> token missing/expired - refresh and retry
    #   403 -> insufficient scope/access - do NOT retry with same token
    #   500 -> gateway/integration failure - log Correlation-ID, retry per policy
    #   503 -> transient - retry per policy
    #
    # Returns a UserError to raise, or None if the status is 200.
    # ================================================================

    def _raise_for_http_status(self, response, response_data, response_text, audit_log, start_time, context):
        status = response.status_code

        if status == 200:
            return None

        if status == 400:
            ApiAuditService.complete(audit_log, start_time, 400, response_payload=response_data, error_message="Invalid request (HTTP 400)")
            return UserError(_("%s failed: TaxRIS/WSO2 rejected the request as invalid (HTTP 400).\n\nResponse: %s") % (context, response_text))

        if status == 401:
            ApiAuditService.complete(audit_log, start_time, 401, response_payload=response_data, error_message="Missing/expired token (HTTP 401)")
            return UserError(_("%s failed: access token missing or expired (HTTP 401). A fresh token is needed before retrying.") % context)

        if status == 403:
            ApiAuditService.complete(audit_log, start_time, 403, response_payload=response_data, error_message="Insufficient scope/access (HTTP 403)")
            return UserError(_("%s failed: the IFMIS client does not have the required OAuth scope, or access is restricted (HTTP 403). Do not retry with the same credentials - check the configured scope.") % context)

        if status == 500:
            ApiAuditService.complete(audit_log, start_time, 500, response_payload=response_data, error_message="Gateway/integration failure (HTTP 500)")
            return UserError(_("%s failed: internal gateway/integration failure (HTTP 500). Follow the retry/support procedure.\n\nResponse: %s") % (context, response_text))

        if status == 503:
            ApiAuditService.complete(audit_log, start_time, 503, response_payload=response_data, error_message="Service temporarily unavailable (HTTP 503)")
            return UserError(_("%s failed: TaxRIS/WSO2 is temporarily unavailable (HTTP 503). Apply the transient retry policy.") % context)

        # Any other unexpected status
        ApiAuditService.complete(audit_log, start_time, status, response_payload=response_data, error_message="Unexpected HTTP status %s" % status)
        return UserError(_("%s failed with an unexpected HTTP status %s.\n\nResponse: %s") % (context, status, response_text))

    # ================================================================
    # PARSE RESPONSE
    # ================================================================

    def _parse_response(self, response):
        try:
            return response.json()
        except ValueError:
            return {"raw_response": response.text or ""}