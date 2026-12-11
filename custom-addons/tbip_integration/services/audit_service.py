import json
import logging
import time

from odoo import fields


_logger = logging.getLogger(__name__)


class ApiAuditService:

    SENSITIVE_HEADERS = {
        "authorization",
        "access-token",
        "x-api-key",
        "api-key",
    }

    SENSITIVE_FIELDS = {
        "access_token",
        "client_secret",
        "password",
        "token",
        "secret",
    }

    @classmethod
    def sanitize_headers(cls, headers):
        if not headers:
            return {}

        sanitized = {}

        for key, value in dict(headers).items():

            if key.lower() in cls.SENSITIVE_HEADERS:
                sanitized[key] = "********"
            else:
                sanitized[key] = value

        return sanitized

    @classmethod
    def sanitize_payload(cls, payload):

        if payload is None:
            return None

        if isinstance(payload, dict):

            sanitized = {}

            for key, value in payload.items():

                if key.lower() in cls.SENSITIVE_FIELDS:
                    sanitized[key] = "********"
                else:
                    sanitized[key] = cls.sanitize_payload(value)

            return sanitized

        if isinstance(payload, list):

            return [cls.sanitize_payload(item) for item in payload]

        return payload

    @classmethod
    def serialize(cls, value):

        if value is None:
            return False

        try:

            sanitized = cls.sanitize_payload(value)

            return json.dumps(
                sanitized,
                ensure_ascii=False,
                default=str,
            )

        except Exception:

            return str(value)

    @classmethod
    def start(
        cls,
        env,
        integration,
        direction,
        api_name,
        endpoint,
        http_method,
        request_headers=None,
        request_payload=None,
        trace_id=None,
        idempotency_key=None,
        request_ip=None,
        model_name=None,
        record_id=None,
        record_reference=None,
    ):

        try:

            AuditLog = env["audit.log"].sudo()

            token_present = False

            if request_headers:

                for key in request_headers:

                    if key.lower() in cls.SENSITIVE_HEADERS:
                        token_present = True
                        break

            audit = AuditLog.create(
                {
                    "integration": integration,
                    "direction": direction,
                    "api_name": api_name,
                    "api_endpoint": endpoint,
                    "http_method": (http_method.lower() if http_method else False),
                    "trace_id": trace_id,
                    "idempotency_key": idempotency_key,
                    "request_headers": cls.serialize(request_headers),
                    "request_payload": cls.serialize(request_payload),
                    "request_ip": request_ip,
                    "token_present": token_present,
                    "model_name": model_name,
                    "record_id": record_id,
                    "record_reference": record_reference,
                    "timestamp": fields.Datetime.now(),
                }
            )

            _logger.info("API audit log STARTED: id=%s endpoint=%s trace_id=%s",audit.id,endpoint,trace_id,)

            return audit

        except Exception:
            _logger.exception("Could not create API audit log for endpoint %s",endpoint,)

            return None

    @classmethod
    def complete(
        cls,
        audit,
        start_time,
        status_code,
        response_payload=None,
        response_headers=None,
        error_message=None,
    ):

        if not audit:
            _logger.warning("API audit COMPLETE skipped because audit record is empty.")
            return

        try:

            # --------------------------------------------------------
            # Calculate response time
            # --------------------------------------------------------

            response_time_ms = int((time.perf_counter() - start_time) * 1000)

            # --------------------------------------------------------
            # Determine success / failure
            # --------------------------------------------------------

            if 200 <= int(status_code) < 300:
                state = "success"
            else:
                state = "failed"

            # --------------------------------------------------------
            # Prepare values
            # --------------------------------------------------------

            values = {
                "status_code": int(status_code),
                "response_time_ms": response_time_ms,
                "state": state,
                "response_payload": cls.serialize(response_payload),
                "response_headers": cls.serialize(response_headers),
                "error_message": error_message or False,
                "completed_at": fields.Datetime.now(),
            }

            _logger.info("API audit log COMPLETE: id=%s status=%s state=%s",audit.id,status_code,state,)

            # --------------------------------------------------------
            # Update audit record
            # --------------------------------------------------------
            audit.sudo().write(values)
            _logger.info("API audit log UPDATED successfully: id=%s",audit.id,)

        except Exception as e:
            _logger.exception("FAILED TO COMPLETE API AUDIT LOG: %s",str(e),)