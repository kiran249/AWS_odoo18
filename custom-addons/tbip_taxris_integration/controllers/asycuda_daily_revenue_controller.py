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

ENDPOINT_NAME = "asycuda.daily_revenue"

RETRY_AFTER_SECONDS = "5"
TRANSIENT_DB_ERRORS = (psycopg2.OperationalError, psycopg2.InterfaceError)

# VR-R02 / INT002.01 - required fields per record. currency_purpose is
# optional per spec (blank allowed when currency is USD for non-purpose
# cases), so it is deliberately NOT in this list.
REQUIRED_FIELDS = [
    "tax_code",
    "collection_centre",
    "bank_name",
    "bank_branch",
    "bank_account_number",
    "tin_number",
    "payment_reference_number",
    "collection_date",
    "currency",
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

    # First try ISO date or ISO timestamp.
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

    raise ValueError(
        "Unsupported or invalid collection_date format"
    )


def _parse_iso_datetime(value):
    """
    Validate and normalize a timestamp to Odoo's expected format:
    YYYY-MM-DD HH:MM:SS.

    Supports ISO 8601 timestamps with Z or timezone offsets,
    as well as explicitly supported timestamp formats.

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
            raise ValueError(
                "Unsupported or invalid timestamp format"
            )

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


class AsycudaDailyRevenueController(http.Controller):

    @http.route(
        "/api/v1/customs/daily-revenue",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_daily_revenue(self, **kwargs):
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
            api_name="Daily Revenue Collection",
            endpoint="/api/v1/customs/daily-revenue",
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

        if not isinstance(payload, list) or not payload:
            return self._error(400, "VALIDATION_ERROR", "Payload must be a non-empty JSON array of records", trace_id, audit_log, start_time)

        # ============================================================
        # VR-R04-P2: same Idempotency-Key + IDENTICAL payload -> return
        # the cached aggregate response, no re-post.
        #
        # If the key matches but the payload is DIFFERENT, we deliberately
        # do NOT reject here. The validation spec has no rule for that
        # case at the key level - the actual duplicate rule that applies
        # (VR-R04-N1, "same reference number but different amount/
        # currency") is a per-record check on payment_reference_number,
        # handled below in _process_record(). Rejecting on the key alone
        # was intercepting that check before it could ever run.
        # ============================================================
        request_hash = _request_fingerprint(payload)
        Log = request.env["taxris.idempotency.log"].sudo()  # generic log, reused across integrations
        existing_log = Log.search(
            [("idempotency_key", "=", idempotency_key_header), ("endpoint", "=", ENDPOINT_NAME)],
            limit=1,
        )
        if existing_log and existing_log.request_hash and existing_log.request_hash == request_hash:
            _logger.info("Duplicate Idempotency-Key %s for %s, returning cached response", idempotency_key_header, ENDPOINT_NAME)
            ApiAuditService.complete(
                audit_log, start_time, existing_log.status_code,
                self._safe_json_loads(existing_log.response_json),
                error_message="Duplicate Idempotency-Key. Returning previously cached response.",
            )
            return Response(existing_log.response_json, content_type="application/json", status=existing_log.status_code)

        # ============================================================
        # Process each record independently (VR-R02/R03/R04 per record).
        # One bad record should not take down the other 99 - each gets
        # its own savepoint.
        # ============================================================
        accepted_ids, rejected, errors = [], [], []

        for index, record in enumerate(payload):
            try:
                with request.env.cr.savepoint():
                    receipt = self._process_record(record, idempotency_key_header)
                    accepted_ids.append(receipt.id)
            except _RecordValidationError as exc:
                rejected.append(index)
                errors.append({"index": index, "field": exc.field, "code": exc.code, "message": exc.message})
                _logger.warning("ASYCUDA daily revenue record %s rejected: %s", index, exc.message)
            except pg_errors.UniqueViolation:
                rejected.append(index)
                errors.append({"index": index, "code": "DUPLICATE_CONFLICT", "message": "Duplicate payment_reference_number"})
            except TRANSIENT_DB_ERRORS:
                # VR-R05-N1: a transient DB error means we can't trust
                # the rest of this transaction either - abort the whole
                # batch with 503 so WSO2 retries the full request.
                _logger.exception("Transient database error while posting ASYCUDA daily revenue record %s", index)
                return self._error(
                    503, "SERVICE_UNAVAILABLE", "IFMIS is temporarily unavailable. Please retry.",
                    trace_id, audit_log, start_time, headers=[("Retry-After", RETRY_AFTER_SECONDS)],
                )
            except Exception as exc:
                rejected.append(index)
                errors.append({"index": index, "code": "SYSTEM_ERROR", "message": str(exc)})
                _logger.exception("ASYCUDA daily revenue record %s failed unexpectedly", index)

                # Determine the overall processing status.
        status = "SUCCESS" if not rejected else ("FAILED" if not accepted_ids else "PARTIAL")

        # Check whether every rejected record failed because of a duplicate.
        all_rejections_are_duplicates = bool(
            rejected
            and not accepted_ids
            and all(err.get("code") == "DUPLICATE_CONFLICT" for err in errors))

        # Determine the HTTP status BEFORE building the response body.
        if accepted_ids:
            http_status = 200
        elif all_rejections_are_duplicates:
            http_status = 409
        else:
            http_status = 400

        # Build the response using the correct code.
        response_body = {
            "status": status,
            "code": str(http_status),
            "message": ("Duplicate reference_number" if all_rejections_are_duplicates else "Request processed."),
            "trace_id": trace_id,
            "details": {
                "records_received": len(payload),
                "records_accepted": len(accepted_ids),
                "records_rejected": len(rejected),
            },
            "errors": errors,
            "processed_at": _now_iso(),
        }

        response_json = json.dumps(response_body)

        # Save the idempotency log when at least one record was accepted.
        if accepted_ids:
            Log.create({
                "idempotency_key": idempotency_key_header,
                "endpoint": ENDPOINT_NAME,
                "status_code": http_status,
                "response_json": response_json,
                "request_hash": request_hash,
            })

        ApiAuditService.complete(audit_log,start_time,http_status,response_body,)

        return Response(response_json,content_type="application/json",status=http_status,)

    # --------------------------------------------------------------
    # One record
    # --------------------------------------------------------------
    def _process_record(self, record, idempotency_key_header):
        env = request.env
        Receipt = env["revenue.receipt"].sudo()

        # ------------------------------------------------------------
        # VR-R02-N1: mandatory fields present
        # ------------------------------------------------------------
        missing = [f for f in REQUIRED_FIELDS if record.get(f) in (None, "")]
        if missing:
            raise _RecordValidationError("VALIDATION_ERROR", "Missing required field(s): %s" % ", ".join(missing))

        # ------------------------------------------------------------
        # VR-R04-P1 / VR-R04-N1: duplicate check on payment_reference_number.
        # Same ref + same amount + same currency -> idempotent, return
        # the existing record. Same ref + different amount OR currency
        # -> business duplicate, rejected.
        # ------------------------------------------------------------
        existing = Receipt.search(
            [("payment_reference_number", "=", record["payment_reference_number"]),
             ("transaction_type", "!=", "refund"),
             ("revenue_type", "=", "asycuda")],
            limit=1,
        )
        if existing:
            try:
                same_amount = float(existing.amount) == float(record["amount"])
            except (TypeError, ValueError):
                same_amount = False
            same_currency = existing.currency == record.get("currency")
            if same_amount and same_currency:
                return existing  # genuinely idempotent
            raise _RecordValidationError(
                "DUPLICATE_CONFLICT",
                'payment_reference_number "%s" already exists with a different amount or currency'
                % record["payment_reference_number"],
                field="payment_reference_number",
            )

        # ------------------------------------------------------------
        # VR-R02-N2: amount must be a valid number > 0
        # ------------------------------------------------------------
        try:
            amount = float(record["amount"])
        except (TypeError, ValueError):
            raise _RecordValidationError("VALIDATION_ERROR", "amount must be a valid number", field="amount")
        if amount <= 0:
            raise _RecordValidationError("VALIDATION_ERROR", "amount must be greater than zero", field="amount")

        # ------------------------------------------------------------
        # VR-R02-N4: DATE/TIMESTAMP VALIDATION AND NORMALIZATION
        # ------------------------------------------------------------
        try:
            collection_date = _parse_date(
                record.get("collection_date")
            )

            received_timestamp = _parse_iso_datetime(
                record.get("timestamp")
            )

        except ValueError as e:
            raise _RecordValidationError(
                "VALIDATION_ERROR",
                "Invalid date/timestamp format: %s" % str(e),
                field="collection_date/timestamp",
            )


        # ------------------------------------------------------------
        # ENSURE REQUIRED DATE/TIMESTAMP VALUES ARE NOT EMPTY
        # ------------------------------------------------------------
        if not collection_date:
            raise _RecordValidationError(
                "VALIDATION_ERROR",
                "collection_date must contain a valid date",
                field="collection_date",
            )

        if not received_timestamp:
            raise _RecordValidationError(
                "VALIDATION_ERROR",
                "timestamp must contain a valid timestamp",
                field="received_timestamp",
            )

        # ------------------------------------------------------------
        # VR-R02-N3: currency must be a known IFMIS currency
        # ------------------------------------------------------------
        currency = env["res.currency"].sudo().search([("name", "=", record.get("currency"))], limit=1)
        if not currency:
            raise _RecordValidationError("VALIDATION_ERROR", "Unknown currency code: %s" % record.get("currency"), field="currency")

        # ------------------------------------------------------------
        # VR-R03-N1: tax_code must map to an IFMIS master record.
        #
        # ASSUMPTION TO CONFIRM: no dedicated "tax code master" model
        # has been confirmed yet (same placeholder gap your TaxRIS
        # controller has for revenue_code). Validating against
        # account.account by code is the closest existing master data
        # available, mirroring how coa_code is validated for TaxRIS.
        # If ASYCUDA tax codes should map to a different/dedicated
        # table instead, swap the model/domain below for that one.
        # ------------------------------------------------------------
        tax_code = record.get("tax_code")
        revenue_account = env["account.account"].sudo().search([("code", "=", tax_code)], limit=1)
        if not revenue_account:
            raise _RecordValidationError(
                "VALIDATION_ERROR", "Unknown tax_code: %s" % tax_code, field="tax_code",
            )

        # ------------------------------------------------------------
        # VR-R03-N2: bank_name AND bank_branch must both map to a
        # known IFMIS bank journal. ASYCUDA sends a NAME, not a code.
        # ------------------------------------------------------------
        bank_name = record.get("bank_name")
        bank_branch = record.get("bank_branch")
        bank_journal = env["account.journal"].sudo().search(
            [("code", "=", bank_name), ("type", "=", "bank")], limit=1
        )
        if not bank_journal:
            raise _RecordValidationError("VALIDATION_ERROR", "Unknown bank_name: %s" % bank_name, field="bank_name")

        # Branch check: only enforced if account.journal actually has a
        # field to compare against (keeps this from hard-failing if the
        # branch isn't tracked as a separate field in your master data
        # yet - confirm the real field name and tighten this once known).
        if "bank_branch" in bank_journal._fields:
            if bank_journal.bank_branch and bank_journal.bank_branch != bank_branch:
                raise _RecordValidationError(
                    "VALIDATION_ERROR",
                    "bank_branch %s does not match the branch on record for %s" % (bank_branch, bank_name),
                    field="bank_branch",
                )

        # ------------------------------------------------------------
        # Resolve payer by TIN (not in the validation table, but
        # needed to populate partner_id)
        # ------------------------------------------------------------
        tin = _extract_tin_digits(record.get("tin_number"))
        partner = False
        if tin:
            partner = env["res.partner"].sudo().search([("vat", "=", tin)], limit=1)

        vals = {
            "date": collection_date,
            "partner_id": partner.id if partner else False,
            "tin": tin,
            #"amount": amount,
            "currency_id": currency.id,
            "currency": record.get("currency"),
            "source_type": "tax_system",
            "revenue_type": "asycuda",
            "transaction_type": "receipt",
            "state": "draft",  # same as TaxRIS: HoD still reviews/approves
            "source_system": "ASYCUDA",
            "asycuda_tax_code": tax_code,
            "revenue_code": tax_code,
            #"revenue_account_id": revenue_account.id,
            "line_ids": [Command.create({
                "revenue_account_id": revenue_account.id,
                "description": record.get("payment_reference_number"),
                "amount": amount,
            })],
            "collection_centre": record.get("collection_centre"),
            "bank_name": bank_name,
            "bank_code": bank_journal.code,
            "bank_branch": bank_branch,
            "bank_account_number": record.get("bank_account_number"),
            "currency_purpose": record.get("currency_purpose") or False,
            "payment_reference_number": record.get("payment_reference_number"),
            "external_ref_number": record.get("payment_reference_number"),
            "payment_timestamp": received_timestamp,
            "submission_timestamp": received_timestamp,
            "idempotency_key": idempotency_key_header,
            "journal_id": bank_journal.id,
        }
        return Receipt.create(vals)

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


class _RecordValidationError(Exception):
    """One record in the batch failed Layer 2 validation. Caught per-record
    inside the loop above so it doesn't abort the whole batch."""

    def __init__(self, code, message, field=None):
        self.code = code
        self.message = message
        self.field = field
        super().__init__(message)