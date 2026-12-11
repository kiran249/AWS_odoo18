import datetime
import hashlib
import json
import logging
import re
import time
import uuid

import psycopg2
from psycopg2 import errors as pg_errors
from odoo.fields import Command


from odoo import http
from odoo.http import request, Response

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)

ENDPOINT_NAME = "asycuda.refund_request"

RETRY_AFTER_SECONDS = "5"
TRANSIENT_DB_ERRORS = (psycopg2.OperationalError, psycopg2.InterfaceError)

# INT002.02 - currency_purpose optional. Note: no 'currency' field in the
# spec's minimum data elements for this endpoint - it's derived from the
# matched original receipt instead (see below).
REQUIRED_FIELDS = [
    "tin_number",
    "collection_date",
    "payment_reference_number",
    "amount",
    "timestamp",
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

    ISO 8601 timestamps are also accepted; their date component is used.

    Returns None for empty values.
    Raises ValueError for invalid or unsupported values.
    """
    if value is None or value == "":
        return None

    if not isinstance(value, str):
        raise ValueError("Date must be a string")

    value = value.strip()

    if not value:
        return None

    # Try an ISO date or ISO timestamp first.
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value

    try:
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

    raise ValueError("Unsupported or invalid collection_date format")


def _parse_iso_datetime(value):
    """
    Validate and normalize a timestamp to Odoo's expected format:
    YYYY-MM-DD HH:MM:SS.

    Supports ISO 8601 timestamps with Z or timezone offsets,
    and explicitly supported alternative formats.

    Timezone-aware timestamps are converted to UTC.
    Timestamps without timezone information are assumed to be UTC.

    Returns None for empty values.
    Raises ValueError for invalid or unsupported values.
    """
    if value is None or value == "":
        return None

    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")

    value = value.strip()

    if not value:
        return None

    # Reject date-only values. A timestamp must include a time component.
    if "T" not in value and " " not in value:
        raise ValueError("Timestamp must include both date and time")

    # Convert the ISO 8601 Z suffix to a UTC offset.
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value

    try:
        parsed = datetime.datetime.fromisoformat(normalized)

    except ValueError:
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
            raise ValueError("Unsupported or invalid timestamp format")

    # Convert timezone-aware timestamps to UTC.
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(datetime.timezone.utc)
        parsed = parsed.replace(tzinfo=None)

    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def _extract_tin_digits(value):
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    return digits or None


def _request_fingerprint(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _now_iso():
    from odoo import fields as odoo_fields
    return odoo_fields.Datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")


class AsycudaRefundController(http.Controller):

    @http.route(
        "/api/v1/customs/refund-requests",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_refund_request(self, **kwargs):
        start_time = time.perf_counter()

        trace_id = request.httprequest.headers.get("Correlation-ID") or str(uuid.uuid4())
        headers = dict(request.httprequest.headers)
        idempotency_key_header = request.httprequest.headers.get("Idempotency-Key")

        try:
            payload = json.loads(request.httprequest.data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = None

        audit_log = ApiAuditService.start(
            request.env,
            integration="asycuda",
            direction="inbound",
            api_name="Refund Bill Request",
            endpoint="/api/v1/customs/refund-requests",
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
        if payload is None or not isinstance(payload, dict) or not payload:
            return self._error(400, "VALIDATION_ERROR", "Invalid or empty JSON body", trace_id, audit_log, start_time)

        Receipt = request.env["revenue.receipt"].sudo()

        # revenue_type is included (not just source_type) because
        # source_type="tax_system" is now shared with TaxRIS records -
        # without this, an ASYCUDA refund lookup could match a TaxRIS
        # record that happens to carry the same payment_reference_number.
        refund_duplicate_domain = [
            ("payment_reference_number", "=", payload.get("payment_reference_number")),
            ("transaction_type", "=", "refund"),
            ("source_type", "=", "tax_system"),
            ("revenue_type", "=", "asycuda"),
        ]

        # ============================================================
        # VR-F04-P2: same Idempotency-Key + IDENTICAL payload -> return
        # the cached response, no re-post.
        #
        # THE FIX: if the key matches but the payload is DIFFERENT, we
        # do NOT reject here anymore. Previously this returned a hard
        # 409 IDEMPOTENCY_CONFLICT for ANY reuse of a key that had ever
        # succeeded before - which also meant that once you fixed a
        # validation error and tried the corrected payload under the
        # same key, you'd never even reach the validation logic below
        # to see if the fix actually worked. The real duplicate rule
        # that should apply here (VR-F04-N1 - same reference number,
        # different amount) is a business-level check on
        # payment_reference_number, not a key-level check, and it's
        # already handled a few lines down.
        # ============================================================
        request_hash = _request_fingerprint(payload)
        Log = request.env["taxris.idempotency.log"].sudo()
        existing_log = Log.search(
            [("idempotency_key", "=", idempotency_key_header), ("endpoint", "=", ENDPOINT_NAME)],
            limit=1,
        )
        if existing_log and existing_log.request_hash and existing_log.request_hash == request_hash:
            ApiAuditService.complete(
                audit_log, start_time, existing_log.status_code,
                self._safe_json_loads(existing_log.response_json),
                error_message="Duplicate Idempotency-Key. Returning previously cached response.",
            )
            return Response(existing_log.response_json, content_type="application/json", status=existing_log.status_code)

        # ============================================================
        # Required fields
        # ============================================================
        missing = [f for f in REQUIRED_FIELDS if payload.get(f) in (None, "")]
        if missing:
            return self._error(400, "VALIDATION_ERROR", "Missing required field(s): %s" % ", ".join(missing), trace_id, audit_log, start_time)

        # ============================================================
        # VR-F04-N1: business duplicate - this payment_reference_number
        # already has a registered ASYCUDA refund.
        # ============================================================
        if Receipt.search_count(refund_duplicate_domain):
            return self._error(409, "DUPLICATE_CONFLICT", "Duplicate reference_number", trace_id, audit_log, start_time)

        # ============================================================
        # Amount
        # ============================================================
        try:
            refund_amount = float(payload.get("amount"))
        except (TypeError, ValueError):
            return self._error(400, "VALIDATION_ERROR", "amount must be a valid number", trace_id, audit_log, start_time)
        if refund_amount <= 0:
            return self._error(400, "VALIDATION_ERROR", "amount must be greater than zero", trace_id, audit_log, start_time)

        # ============================================================
        # VR-F04: DATE/TIMESTAMP VALIDATION AND NORMALIZATION
        # ============================================================
        try:
            collection_date = _parse_date(payload.get("collection_date"))
            request_timestamp = _parse_iso_datetime(payload.get("timestamp"))

        except ValueError as e:
            return self._error(
                400,
                "VALIDATION_ERROR",
                "Invalid date/timestamp format: %s" % str(e),
                trace_id,
                audit_log,
                start_time,
            )

        # Ensure both parsed values are available.
        if not collection_date:
            return self._error(
                400,
                "VALIDATION_ERROR",
                "collection_date must contain a valid date",
                trace_id,
                audit_log,
                start_time,
            )

        if not request_timestamp:
            return self._error(
                400,
                "VALIDATION_ERROR",
                "timestamp must contain a valid timestamp",
                trace_id,
                audit_log,
                start_time,
            )
        # ============================================================
        # Find the original revenue receipt being refunded, and apply
        # the business rule: refund amount must not exceed what was
        # originally collected.
        # ============================================================
        original_receipt = Receipt.search(
            [
                ("payment_reference_number", "=", payload.get("payment_reference_number")),
                ("transaction_type", "=", "receipt"),
                ("source_type", "=", "tax_system"),
                ("revenue_type", "=", "asycuda"),
            ],
            limit=1,
        )
        if not original_receipt:
            return self._error(
                400, "VALIDATION_ERROR",
                "No original revenue receipt found for payment_reference_number %s - "
                "cannot register a refund against an unknown collection."
                % payload.get("payment_reference_number"),
                trace_id, audit_log, start_time,
            )
        if refund_amount > original_receipt.amount:
            return self._error(
                400, "VALIDATION_ERROR",
                "Refund amount (%s) exceeds originally collected amount (%s)."
                % (refund_amount, original_receipt.amount),
                trace_id, audit_log, start_time,
            )

        tin = _extract_tin_digits(payload.get("tin_number"))
        partner = False
        if tin:
            partner = request.env["res.partner"].sudo().search([("vat", "=", tin)], limit=1)

        vals = {
            "date": collection_date,
            "partner_id": partner.id if partner else original_receipt.partner_id.id,
            "tin": tin,
            #"amount": refund_amount,
            "currency_id": original_receipt.currency_id.id,
            "currency": original_receipt.currency,
            "source_type": "tax_system",
            "revenue_type": "asycuda",
            "transaction_type": "refund",
            # draft, NOT auto-approved: this is a REQUEST, Treasury must
            # review and approve before any money moves or ASYCUDA is
            # told anything. Approving triggers the outbound confirmation
            # automatically (see revenue_receipt_asycuda.py write()).
            "state": "draft",
            "source_system": "ASYCUDA",
            "payment_reference_number": payload.get("payment_reference_number"),
            "external_ref_number": payload.get("payment_reference_number"),
            "currency_purpose": payload.get("currency_purpose") or False,
            "submission_timestamp": request_timestamp,
            #"revenue_account_id": original_receipt.revenue_account_id.id,
            "idempotency_key": idempotency_key_header,
            "revenue_receipt_id": original_receipt.id,
             "line_ids": original_receipt._prepare_refund_lines(refund_amount),
            "asycuda_refund_requested_amount": refund_amount,  # keep
        }

        try:
            with request.env.cr.savepoint():
                refund = Receipt.create(vals)
                original_receipt.revenue_receipt_id = refund.id
                response_body = {
                    "status": "SUCCESS",
                    "code": "200",
                    "message": "Refund request registered and pending Treasury review.",
                    "ifmis_reference": refund.name,
                    "trace_id": trace_id,
                    "processed_at": _now_iso(),
                }
                response_json = json.dumps(response_body)
                # Only written here, in the success path - a validation
                # failure never reaches this point, so the Idempotency-Key
                # is never "burned" by a failed attempt and stays reusable
                # with corrected data, same as the TaxRIS controllers.
                Log.create({
                    "idempotency_key": idempotency_key_header,
                    "endpoint": ENDPOINT_NAME,
                    "status_code": 200,
                    "response_json": response_json,
                    "ifmis_reference": response_body["ifmis_reference"],
                    "request_hash": request_hash,
                })
        except pg_errors.UniqueViolation:
            return self._error(409, "DUPLICATE_CONFLICT", "Duplicate reference_number", trace_id, audit_log, start_time)
        except TRANSIENT_DB_ERRORS:
            _logger.exception("Transient database error while registering ASYCUDA refund %s", payload.get("payment_reference_number"))
            return self._error(
                503, "SERVICE_UNAVAILABLE", "IFMIS is temporarily unavailable. Please retry.",
                trace_id, audit_log, start_time, headers=[("Retry-After", RETRY_AFTER_SECONDS)],
            )
        except Exception:
            _logger.exception("Failed to register ASYCUDA refund request %s (trace_id=%s)", payload.get("payment_reference_number"), trace_id)
            return self._error(500, "SYSTEM_FAILURE", "Unexpected error while registering the refund request", trace_id, audit_log, start_time)

        ApiAuditService.complete(audit_log, start_time, 200, response_body)
        return Response(response_json, content_type="application/json", status=200)

    @staticmethod
    def _safe_json_loads(value):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return value

    @staticmethod
    def _error(status, error_code, message, trace_id, audit_log=None, start_time=None, headers=None):
        body = {"status": "ERROR", "error_code": error_code, "message": message, "trace_id": trace_id}
        if audit_log:
            ApiAuditService.complete(audit_log, start_time, status, body, error_message=message)
        return Response(json.dumps(body), content_type="application/json", status=status, headers=headers or [])