import json
import logging
import time
import uuid

from datetime import datetime

import psycopg2

from odoo import http, _
from odoo.http import request, Response

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService


_logger = logging.getLogger(__name__)

def _parse_payment_date(value):
    """
    Validate and normalize payment_date to YYYY-MM-DD.

    Supported formats:
        YYYY-MM-DD
        YYYY/MM/DD
        DD/MM/YYYY
        DD-MM-YYYY
        DD.MM.YYYY

    Returns None for empty values.
    Raises ValueError for invalid dates.
    """
    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError("payment_date must be a string")

    value = value.strip()

    if not value:
        return None

    # Try the standard ISO date format first.
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
        return parsed.date().isoformat()
    except ValueError:
        pass

    # Try explicitly supported alternative formats.
    supported_formats = [
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
    ]

    for fmt in supported_formats:
        try:
            parsed = datetime.strptime(value, fmt)
            return parsed.date().isoformat()
        except ValueError:
            continue

    raise ValueError("Unsupported or invalid payment_date format")


class FinLinkPaymentStatusController(http.Controller):

    # ---------------------------------------------------------
    # JSON response helper
    # ---------------------------------------------------------
    @staticmethod
    def _json_response(data, status=200, headers=None):
        response_headers = [("Content-Type", "application/json")]

        if headers:
            response_headers.extend(headers)

        return Response(
            json.dumps(data, ensure_ascii=False, default=str),
            status=status,
            headers=response_headers,
        )

        # ---------------------------------------------------------
    # Validate one payment status item
    # ---------------------------------------------------------
    @staticmethod
    def _validate_item(item):
        if not isinstance(item, dict):
            return "Each payment item must be a JSON object."

        required_fields = ["pv_no", "code", "message", "payment_date"]

        for field_name in required_fields:
            value = item.get(field_name)

            if value is None or not str(value).strip():
                return "%s is required." % field_name

        try:
            _parse_payment_date(item["payment_date"])
        except (ValueError, TypeError):
            return (
                "payment_date must contain a valid date. "
                "Supported formats: YYYY-MM-DD, YYYY/MM/DD, "
                "DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY."
            )

        return None

    # ---------------------------------------------------------
    # Find the payment using the voucher number
    # ---------------------------------------------------------
    @staticmethod
    def _find_payment(pv_no):
        # Do not use limit=1 here. We need to detect duplicate voucher numbers.
        return request.env["account.payment"].sudo().search(
            [("voucher_number", "=", pv_no)],
        )

    # ---------------------------------------------------------
    # Update the payment status
    # ---------------------------------------------------------
    @staticmethod
    def _update_payment(payment, item):
        """
        Update the matching account.payment record.

        The following fields must exist on account.payment:
            finlink_status
            finlink_response_code
            finlink_response_message
            finlink_transaction_date
        """

        # Normalize the incoming payment date before saving.
        payment_date = _parse_payment_date(item["payment_date"])

        if not payment_date:
            raise ValueError("payment_date must contain a valid date")

        required_update_fields = {
            "finlink_status": str(item["code"]).strip(),
            "finlink_response_code": str(item["code"]).strip(),
            "finlink_response_message": str(item["message"]).strip(),
            "finlink_transaction_date": payment_date,
        }

        # Check whether all required fields exist on account.payment.
        missing_fields = [
            field_name
            for field_name in required_update_fields
            if field_name not in payment._fields
        ]

        if missing_fields:
            raise ValueError(
                "The following fields are not defined on account.payment: %s"
                % ", ".join(missing_fields)
            )

        # Duplicate protection: ignore an identical status update.
        if (
            payment.finlink_response_code == str(item["code"]).strip()
            and payment.finlink_response_message == str(item["message"]).strip()
            and (payment.finlink_transaction_date or "").strip() == payment_date
        ):
            return False

        payment.write(required_update_fields)

        return True
    # ---------------------------------------------------------
    # INBOUND PAYMENT STATUS CALLBACK
    # ---------------------------------------------------------
   
    @http.route(
        "/api/v1/ifmis/payment/status",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_payment_status(self, **kwargs):
        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or str(uuid.uuid4())
        )

        start_time = time.perf_counter()
        audit_log = None

        try:
            # -------------------------------------------------
            # Read the request payload
            # -------------------------------------------------
            payload = request.httprequest.get_json(silent=True)

            if not isinstance(payload, dict):
                message = "Request body must be a valid JSON object."
                _logger.warning("%s; trace_id=%s", message, trace_id)
                return self._json_response(
                    {
                        "success": False,
                        "message": message,
                    },
                    status=400,
                )

            payment_items = payload.get("payment_items")

            if not isinstance(payment_items, list) or not payment_items:
                message = "payment_items must be a non-empty list."
                _logger.warning("%s; trace_id=%s", message, trace_id)
                return self._json_response(
                    {
                        "success": False,
                        "message": message,
                    },
                    status=400,
                )

            # -------------------------------------------------
            # Start audit logging
            # -------------------------------------------------
            audit_log = ApiAuditService.start(
                request.env,
                integration="finlink",
                direction="inbound",
                api_name="Payment Status Callback",
                endpoint="/payment/status",
                http_method="POST",
                request_headers=dict(request.httprequest.headers),
                request_payload=payload,
                trace_id=trace_id,
                model_name="account.payment",
            )

            results = []

            # -------------------------------------------------
            # Process each payment separately
            # -------------------------------------------------
            for item in payment_items:

                validation_error = self._validate_item(item)
                if validation_error:
                    _logger.warning(
                        "Invalid FinLink payment status item: pv_no=%s, "
                        "message=%s, trace_id=%s",
                        item.get("pv_no") if isinstance(item, dict) else None,
                        validation_error,
                        trace_id,
                    )
                    results.append({
                        "pv_no": (item.get("pv_no") if isinstance(item, dict) else None),
                        "message": validation_error,
                    })
                    continue

                pv_no = str(item["pv_no"]).strip()

                try:
                    # Use a savepoint so one failed item does not
                    # prevent the remaining items from processing.
                    with request.env.cr.savepoint():

                        payment = self._find_payment(pv_no)
                        if not payment:
                            message = (
                                 "An unknown pv_no: %s; trace_id=%s" % (pv_no, trace_id))
                            _logger.warning(message)

                            results.append({
                                "pv_no": pv_no,
                                "message": message,
                            })
                            continue

                        if len(payment) > 1:
                            message = (
                                "Multiple account.payment records found "
                                "for pv_no=%s; trace_id=%s"
                                % (pv_no, trace_id)
                            )
                            _logger.error(message)

                            results.append({
                                "pv_no": pv_no,
                                "message": message,
                            })
                            continue

                        updated = self._update_payment(payment, item)
                        print("updated======================",updated)

                        if updated:
                            message = (
                                "Payment status updated: pv_no=%s, code=%s, trace_id=%s" % (pv_no, item["code"], trace_id))
                            _logger.info(message)
                        else:
                            message = (
                                "Duplicate status ignored: pv_no=%s, code=%s, trace_id=%s" % (pv_no, item["code"], trace_id))
                            _logger.info(message)

                        results.append({
                            "pv_no": pv_no,
                            "message": message,
                        })

                except (psycopg2.OperationalError,
                        psycopg2.InterfaceError):
                    # A database connection failure may be temporary.
                    raise

                except Exception as error:
                    # Keep the response message aligned with the logger message.
                    # The detailed exception traceback remains in the server log.
                    message = (
                        "Failed to process FinLink status for pv_no=%s; trace_id=%s; error=%s" % (pv_no, trace_id, str(error)))
                    _logger.exception(message)

                    results.append({
                        "pv_no": pv_no,
                        "message": str(error),
                    })

            response_data = {
                "success": True,
                "result": results,
            }

            ApiAuditService.complete(
                audit_log,
                start_time,
                200,
                response_payload=response_data,
            )

            return self._json_response(response_data, status=200)

        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            message = (
                "Database connection failure while processing "
                "FinLink callback; trace_id=%s" % trace_id
            )
            _logger.exception(message)

            return self._json_response(
                {
                    "success": False,
                    "message": message,
                },
                status=503,
                headers=[("Retry-After", "5")],
            )

        except Exception as error:
            message = (
                "Unexpected error in FinLink payment status callback; "
                "trace_id=%s; error=%s" % (trace_id, str(error))
            )
            _logger.exception(message)

            if audit_log:
                try:
                    ApiAuditService.complete(
                        audit_log,
                        start_time,
                        500,
                        error_message=str(error),
                    )
                except Exception:
                    _logger.exception("Failed to complete FinLink callback audit log.")

            return self._json_response(
                {
                    "success": False,
                    "message": message,
                },
                status=500,
            )