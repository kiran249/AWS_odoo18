import datetime
import hashlib
import json
import logging
import re
import time
import uuid

import psycopg2
from psycopg2 import errors as pg_errors

from odoo import http
from odoo.http import request, Response

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

from odoo.fields import Command

_logger = logging.getLogger(__name__)

ENDPOINT_NAME = "revenue.receipts"

# VR-R05: sent with a 503 so the caller (WSO2) knows when to retry.
RETRY_AFTER_SECONDS = "5"

# Temporary database problems: lost connection, deadlock, serialization
# failure, lock/statement timeout. These are NOT the caller's fault and a
# retry can succeed, so they must be answered with 503, not 500.
TRANSIENT_DB_ERRORS = (psycopg2.OperationalError, psycopg2.InterfaceError)

# Section 7.1 - required fields for a receipt.
REQUIRED_FIELDS = [
    "receipt_id",
    "receipt_date",
    "tax_deposit_type",
    "tax_period",
    "amount",
    "currency",
    "bank_transaction_id",
    "bank_code",
    "bank_branch",
    "payment_timestamp",
    "revenue_code",
    "coa_code",
    "idempotency_key",
    "source_system",
    "submission_timestamp",
]


def _parse_date(value):
    """
    Validate an incoming date and convert it to Odoo's YYYY-MM-DD format.

    Supported formats:
        YYYY-MM-DD
        YYYY/MM/DD
        DD/MM/YYYY
        DD-MM-YYYY
        DD.MM.YYYY
        ISO 8601 datetime (date component is extracted)

    Returns:
        YYYY-MM-DD string, or None if the value is empty.

    Raises:
        ValueError if the value is invalid or unsupported.
    """
    if value is None or value == "":
        return None

    # Accept JSON strings only. Do not silently convert arbitrary objects.
    if not isinstance(value, str):
        raise ValueError("Date must be a string")

    value = value.strip()

    if not value:
        return None

    # First try ISO 8601 datetime or date.
    # Examples:
    # 2025-01-05
    # 2025-01-05T10:30:00Z
    # 2025-01-05T10:30:00+05:30
    try:
        normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
        parsed = datetime.datetime.fromisoformat(normalized)
        return parsed.date().isoformat()
    except ValueError:
        pass

    # Try explicitly supported alternative date formats.
    supported_formats = [
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
    ]

    for fmt in supported_formats:
        try:
            parsed = datetime.datetime.strptime(value, fmt)
            return parsed.date().isoformat()
        except ValueError:
            continue

    raise ValueError(
        "Unsupported or invalid date. Expected YYYY-MM-DD, "
        "YYYY/MM/DD, DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, "
        "or a supported ISO 8601 datetime."
    )


def _parse_iso_datetime(value):
    """
    Validate an incoming timestamp and normalize it to Odoo's
    expected UTC datetime string: YYYY-MM-DD HH:MM:SS.

    Supported inputs include:
        2025-01-05T10:30:00Z
        2025-01-05T10:30:00+05:30
        2025-01-05T10:30:00-04:00
        2025-01-05 10:30:00
        2025-01-05T10:30:00

    Policy:
        - Explicit timezone offsets are converted to UTC.
        - Timestamps without timezone information are assumed to
          already represent UTC.
        - Fractional seconds are accepted and removed because
          this integration stores timestamps at second precision.
        - Date-only values are rejected because these fields
          represent timestamps, not dates.

    Returns:
        YYYY-MM-DD HH:MM:SS string, or None if the value is empty.

    Raises:
        ValueError if the timestamp is invalid or unsupported.
    """
    if value is None or value == "":
        return None

    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")

    value = value.strip()

    if not value:
        return None

    # ISO 8601 supports Z and explicit offsets such as +05:30.
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value

    try:
        parsed = datetime.datetime.fromisoformat(normalized)
    except ValueError:
        # Support additional common timestamp representations.
        supported_formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%d/%m/%Y %H:%M:%S",
            "%d-%m-%Y %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
        ]

        parsed = None

        for fmt in supported_formats:
            try:
                parsed = datetime.datetime.strptime(value, fmt)
                break
            except ValueError:
                continue

        if parsed is None:
            raise ValueError(
                "Unsupported or invalid timestamp. Expected an ISO 8601 "
                "timestamp or a supported date-time format."
            )

    # Odoo stores datetime values as UTC without timezone information.
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(datetime.timezone.utc)
        parsed = parsed.replace(tzinfo=None)

    return parsed.strftime("%Y-%m-%d %H:%M:%S")

def _extract_tin_digits(value):
    """TaxRIS sometimes sends the TIN with a prefix, e.g. 'TIN-123456789'.
    Keep only the numeric characters, so it matches a plain numeric TIN
    stored in res.partner.vat. Returns None if no digits are found.
    """
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    return digits or None


def _request_fingerprint(payload):
    """SHA-256 of the payload in canonical form (sorted keys, no extra
    whitespace). Same content -> same hash, however the JSON was formatted.
    Used to tell a genuine retry (same key + same payload) from reuse of an
    Idempotency-Key for a different request.
    """
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def fields_now_iso():
    from odoo import fields as odoo_fields
    return odoo_fields.Datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")


class TaxrisReceiptsController(http.Controller):

    @http.route(
        "/revenue/receipts",
        type="http",
        auth="jwt_ifmis",  # "Authorization: Bearer <token>, OAuth2 Client Credentials"
        methods=["POST"],
        csrf=False,
    )
    def receive_receipt(self, **kwargs):
        start_time = time.perf_counter()

        trace_id = request.httprequest.headers.get("Correlation-ID") or str(uuid.uuid4())
        headers = dict(request.httprequest.headers)
        idempotency_key_header = request.httprequest.headers.get("Idempotency-Key")

        payload = None
        try:
            payload = json.loads(request.httprequest.data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = None

        # Common audit record. Started BEFORE any validation, so every
        # rejected request (even a missing Idempotency-Key) is audited.
        audit_log = ApiAuditService.start(
            request.env,
            integration="taxris",
            direction="inbound",
            api_name="Revenue Receipt",
            endpoint="/revenue/receipts",
            http_method="POST",
            request_headers=headers,
            request_payload=payload,
            trace_id=trace_id,
            idempotency_key=idempotency_key_header,
            request_ip=request.httprequest.remote_addr,
            model_name="revenue.receipt",
        )

        if not idempotency_key_header:
            return self._error(400, "VALIDATION_ERROR", "Missing Idempotency-Key header", trace_id, audit_log, start_time)

        if payload is None:
            return self._error(400, "VALIDATION_ERROR", "Invalid JSON body", trace_id, audit_log, start_time)

        if not isinstance(payload, dict):
            return self._error(400, "VALIDATION_ERROR", "Payload must be a JSON object", trace_id, audit_log, start_time)

        if not payload:
            return self._error(400, "VALIDATION_ERROR", "Empty payload", trace_id, audit_log, start_time)

        Receipt = request.env["revenue.receipt"].sudo()

        # Refunds are stored in the same table (receipt_id holds the
        # refund_id), so a receipt must only be compared with non-refund rows.
        receipt_duplicate_domain = [
            ("receipt_id", "=", payload.get("receipt_id")),
            ("transaction_type", "!=", "refund"),
        ]

        # ============================================================
        # VR-R04-P2  IDEMPOTENT DUPLICATE
        #
        #   same key + same payload       -> 200, cached response, no new posting
        #   same key + different payload  -> never replayed (VR-R04-N1 below)
        # ============================================================

        request_hash = _request_fingerprint(payload)

        Log = request.env["taxris.idempotency.log"].sudo()
        existing_log = Log.search(
            [
                ("idempotency_key", "=", idempotency_key_header),
                ("endpoint", "=", ENDPOINT_NAME),
            ],
            limit=1,
        )

        if existing_log:
            # Rows created before request_hash existed have no hash and
            # cannot be compared: they keep the old replay behaviour.
            same_request = (
                not existing_log.request_hash
                or existing_log.request_hash == request_hash
            )

            if same_request:
                _logger.info(
                    "Duplicate Idempotency-Key %s for %s, returning cached response",
                    idempotency_key_header, ENDPOINT_NAME,
                )

                response_json = existing_log.response_json
                status_code = existing_log.status_code

                try:
                    response_payload = json.loads(response_json)
                except (ValueError, TypeError):
                    response_payload = response_json

                ApiAuditService.complete(
                    audit_log,
                    start_time,
                    status_code,
                    response_payload,
                    error_message=(
                        "Duplicate Idempotency-Key. "
                        "Returning previously cached response."
                    ),
                )
                return Response(
                    response_json,
                    content_type="application/json",
                    status=status_code,
                )

            # Same key, different payload.
            if Receipt.search_count(receipt_duplicate_domain):
                return self._error(
                    409, "DUPLICATE_CONFLICT", "Duplicate receipt_id",
                    trace_id, audit_log, start_time,
                )
            return self._error(
                409, "IDEMPOTENCY_CONFLICT",
                "Idempotency-Key was already used with a different request",
                trace_id, audit_log, start_time,
            )

        # --- VR-R02-N1: mandatory field check ---
        missing = [f for f in REQUIRED_FIELDS if payload.get(f) in (None, "")]
        if payload.get("source_system") and payload.get("source_system") != "TaxRIS":
            return self._error(
                400, "VALIDATION_ERROR",
                "source_system must be 'TaxRIS'", trace_id, audit_log, start_time,
            )
        if missing:
            return self._error(
                400, "VALIDATION_ERROR",
                "Missing required field(s): %s" % ", ".join(missing), trace_id, audit_log, start_time,
            )

        # ============================================================
        # VR-R04-N1  BUSINESS DUPLICATE
        #
        # Same receipt_id under a different Idempotency-Key (any amount)
        # = TaxRIS resubmitting something IFMIS already has -> 409.
        # Checked right after the mandatory fields, so a resubmitted
        # receipt is always reported as a duplicate. Message text is the
        # one in Table 17.
        # ============================================================
        if Receipt.search_count(receipt_duplicate_domain):
            _logger.info("Duplicate receipt_id rejected: %s", payload.get("receipt_id"))
            return self._error(
                409, "DUPLICATE_CONFLICT", "Duplicate receipt_id",
                trace_id, audit_log, start_time,
            )

        # --- VR-R02-N2: amount must be a valid number ---
        try:
            amount = float(payload.get("amount"))
        except (TypeError, ValueError):
            return self._error(
                400, "VALIDATION_ERROR", "amount must be a valid number", trace_id, audit_log, start_time,
            )
        if amount <= 0:
            return self._error(
                400, "VALIDATION_ERROR", "amount must be greater than zero", trace_id, audit_log, start_time,
            )

        # --- VR-R02-N4: receipt_date and timestamp format checks ---
        try:
            receipt_date = _parse_date(payload.get("receipt_date"))
            payment_timestamp = _parse_iso_datetime(payload.get("payment_timestamp"))
            submission_timestamp = _parse_iso_datetime(payload.get("submission_timestamp"))
        except ValueError as e:
            return self._error(
                400, "VALIDATION_ERROR",
                "Invalid date/timestamp format: %s" % str(e), trace_id, audit_log, start_time,
            )
        
        # --- Validate that all mandatory date fields contain valid values ---
        if not receipt_date:
            return self._error(
                400,"VALIDATION_ERROR",
                "receipt_date must contain a valid date",trace_id,audit_log,start_time,)

        if not payment_timestamp:
            return self._error(
                400,"VALIDATION_ERROR",
                "payment_timestamp must contain a valid timestamp",trace_id,audit_log,start_time,)

        if not submission_timestamp:
            return self._error(
                400,
                "VALIDATION_ERROR",
                "submission_timestamp must contain a valid timestamp",
                trace_id,
                audit_log,
                start_time,
            )

        # --- Resolve the Payer (partner_id is required on revenue.receipt) ---
        partner = False
        tin = _extract_tin_digits(payload.get("taxpayer_identifier"))
        if tin:
            partner = request.env["res.partner"].sudo().search(
                [("vat", "=", tin)], limit=1
            )
        #if not partner:
        #    partner = request.env["res.partner"].sudo().search(
        #        [("name", "=", "TaxRIS - Pending Identification")], limit=1
        #    )
        #    if not partner:
        #        partner = request.env["res.partner"].sudo().create(
        #            {"name": "TaxRIS - Pending Identification"}
        #        )

        # --- VR-R02-N3: resolve currency by ISO code (e.g. "LAK", "USD") ---
        currency = request.env["res.currency"].sudo().search(
            [("name", "=", payload.get("currency"))], limit=1
        )
        if not currency:
            return self._error(
                400, "VALIDATION_ERROR",
                "Unknown currency code: %s" % payload.get("currency"), trace_id, audit_log, start_time,
            )

        # --- VR-R03-N1: coa_code MUST match a real account, or reject ---
        coa_code = payload.get("coa_code")
        revenue_account = request.env["account.account"].sudo().search(
            [("code", "=", coa_code)], limit=1
        )
        if not revenue_account:
            return self._error(
                400, "VALIDATION_ERROR",
                "Unknown coa_code: %s" % coa_code, trace_id, audit_log, start_time,
            )

        # --- VR-R03-N2: revenue_code master data check ---
        # PLACEHOLDER: still no confirmed master-data model for revenue
        # codes. Stored as raw text only, not validated or mapped yet.
        revenue_code = payload.get("revenue_code")

        # --- VR-R03-N3: bank_code MUST match a real bank journal, or reject ---
        bank_code = payload.get("bank_code")
        bank_journal = request.env["account.journal"].sudo().search(
            [("code", "=", bank_code), ("type", "=", "bank")], limit=1
        )
        if not bank_journal:
            return self._error(
                400, "VALIDATION_ERROR",
                "Unknown bank_code: %s" % bank_code, trace_id, audit_log, start_time,
            )

        # --- payment_method -> account.payment.mode (Required=No, so soft match) ---
        payment_method_raw = payload.get("payment_method")
        payment_mode = False
        if payment_method_raw:
            payment_mode = request.env["account.payment.mode"].sudo().search(
                [("name", "=", payment_method_raw)], limit=1
            )
            if not payment_mode:
                _logger.warning(
                    "payment_method %r from TaxRIS did not match any "
                    "account.payment.mode; leaving payment_mode_id "
                    "blank for manual follow-up.",
                    payment_method_raw,
                )

        vals = {
            "date": receipt_date,
            "partner_id": partner.id,
            "tin": tin,
            "description": payload.get("description"),
            #"amount": amount,
            "currency_id": currency.id,
            "currency": payload.get("currency"),
            #"revenue_account_id": revenue_account.id,
            "line_ids": [Command.create({
                "revenue_account_id": revenue_account.id,
                "description": payload.get("description"),
                "amount": amount,
            })],
            "journal_id": bank_journal.id,
            "payment_mode_id": payment_mode.id if payment_mode else False,
            "source_type": "tax_system",
            "revenue_type": 'taxris',
            "state": "draft",
            "external_ref_number": payload.get("bank_transaction_id"),
            "receipt_id": payload.get("receipt_id"),
            "idempotency_key": idempotency_key_header,
            "tax_deposit_type": payload.get("tax_deposit_type"),
            "tax_period": payload.get("tax_period"),
            "bank_transaction_id": payload.get("bank_transaction_id"),
            "bank_code": bank_code,
            "bank_branch": payload.get("bank_branch"),
            "bank_account_number": payload.get("bank_account_number"),
            "payment_timestamp": payment_timestamp,
            "submission_timestamp": submission_timestamp,
            "revenue_code": revenue_code,
            "coa_code": coa_code,
            "payment_method": payment_method_raw,
            "source_system": payload.get("source_system"),
        }

        # ============================================================
        # POST THE RECEIPT
        #
        # The receipt and its idempotency-log row are written inside ONE
        # savepoint: both are saved or neither is. If anything fails, the
        # savepoint is rolled back, so the transaction stays usable (the
        # audit record can still be completed) and a retry starts clean:
        # no half-posted receipt, no idempotency row for a failed attempt.
        # ============================================================
        try:
            with request.env.cr.savepoint():
                receipt = Receipt.create(vals)

                response_body = {
                    "status": "SUCCESS",
                    "message": "Transaction posted successfully",
                    "ifmis_reference": receipt.name,
                    "trace_id": trace_id,
                    "processed_at": fields_now_iso(),
                }
                response_json = json.dumps(response_body)

                Log.create(
                    {
                        "idempotency_key": idempotency_key_header,
                        "endpoint": ENDPOINT_NAME,
                        "status_code": 200,
                        "response_json": response_json,
                        "ifmis_reference": response_body["ifmis_reference"],
                        "request_hash": request_hash,
                    }
                )

        except pg_errors.UniqueViolation:
            # Two identical requests raced past the checks above and a
            # database unique constraint stopped the second one.
            _logger.info("Duplicate stopped by unique constraint: %s", payload.get("receipt_id"))
            return self._error(
                409, "DUPLICATE_CONFLICT", "Duplicate receipt_id",
                trace_id, audit_log, start_time,
            )

        except TRANSIENT_DB_ERRORS:
            # VR-R05-N1: IFMIS temporarily unavailable -> 503, so WSO2
            # retries (<= 3) and, if it still fails, parks it in the DLQ.
            _logger.exception(
                "Transient database error while posting receipt %s", payload.get("receipt_id"))
            return self._error(
                503, "SERVICE_UNAVAILABLE",
                "IFMIS is temporarily unavailable. Please retry.",
                trace_id, audit_log, start_time,
                headers=[("Retry-After", RETRY_AFTER_SECONDS)],
            )

        except Exception:
            # Details go to the server log (find them with trace_id); the
            # caller does not get internal error text.
            _logger.exception(
                "Failed to create revenue.receipt for %s (trace_id=%s)",
                payload.get("receipt_id"), trace_id)
            return self._error(
                500, "SYSTEM_FAILURE",
                "Unexpected error while posting the receipt",
                trace_id, audit_log, start_time,
            )

        # ============================================================
        # COMPLETE COMMON API AUDIT LOG
        # ============================================================
        ApiAuditService.complete(
            audit_log,
            start_time,
            200,
            response_body,
        )

        return Response(response_json, content_type="application/json", status=200)

    @staticmethod
    def _error(status, error_code, message, trace_id,
               audit_log=None, start_time=None, headers=None):

        body = {
            "status": "ERROR",
            "error_code": error_code,
            "message": message,
            "trace_id": trace_id,
        }

        # Update common audit.log
        if audit_log:
            ApiAuditService.complete(
                audit_log,
                start_time,
                status,
                body,
                error_message=message,
            )

        # Return API error response
        return Response(
            json.dumps(body),
            content_type="application/json",
            status=status,
            headers=headers or [],
        )