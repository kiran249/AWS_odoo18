import base64
import json
import logging
import time
import uuid

from odoo import http
from odoo.http import request, Response

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)

# Must match the "Name" field of your auth.jwt.validator record
# (Settings > Technical > Auth JWT Validators).
JWT_VALIDATOR_NAME = "ifmis"

# Fallback expiry (seconds) used only if the system parameter below is
# not set. Change the actual value via Settings > Technical > System
# Parameters, key: ifmis_auth.token_expire_seconds - no code
# change or redeploy needed.
DEFAULT_TOKEN_EXPIRE_SECONDS = 3600
TOKEN_EXPIRE_SECONDS_PARAM_KEY = "ifmis_auth.token_expire_seconds"

TOKEN_ENDPOINT = "/api/v1/ifmis/oauth/token"
TOKEN_API_NAME = "IFMIS OAuth Token"

# Values that must NEVER reach the audit log
REDACTED = "***REDACTED***"
_SENSITIVE_HEADERS = {"authorization", "proxy-authorization", "cookie"}


class IfmisOAuthController(http.Controller):

    @http.route(
        "/api/v1/ifmis/oauth/token",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def issue_token(self, **kwargs):
        """Client-credentials style token endpoint.

        WSO2 calls this FIRST, with its client_id and client_secret, to
        get a JWT. It then calls the real DMFAS endpoints using that JWT
        as a Bearer token until it expires, then repeats this call.

        Accepts credentials either as form fields (client_id,
        client_secret, grant_type) or as an HTTP Basic Authorization
        header, per the OAuth2 client_credentials convention.

        Every call is written to the common audit log (ApiAuditService),
        like the DMFAS endpoints. The client secret, the Authorization
        header and the issued token are redacted before logging.
        """
        start_time = time.perf_counter()

        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or request.httprequest.headers.get("Correlation-ID")
            or str(uuid.uuid4())
        )

        client_id = kwargs.get("client_id")
        client_secret = kwargs.get("client_secret")
        grant_type = kwargs.get("grant_type")
        auth_method = "body" if client_id else None

        auth_header = request.httprequest.headers.get("Authorization", "")
        if not client_id and auth_header.startswith("Basic "):
            try:
                decoded = base64.b64decode(auth_header[6:]).decode()
                client_id, client_secret = decoded.split(":", 1)
                auth_method = "basic"
            except Exception:
                _logger.info("Malformed Basic auth header on token request.")

        audit_log = self._audit_start(
            trace_id,
            {
                "grant_type": self._clip(grant_type, 64),
                "client_id": self._clip(client_id, 128),
                "client_secret": REDACTED if client_secret else None,
                "auth_method": auth_method,
            },
        )

        def respond(status, body, reason=None, audit_body=None):
            return self._respond(
                audit_log, start_time, trace_id, status, body,
                reason=reason, audit_body=audit_body,
            )

        try:
            if grant_type and grant_type != "client_credentials":
                return respond(
                    400, self._error_body("unsupported_grant_type"),
                    reason="Unsupported grant_type: %s" % self._clip(grant_type, 64),
                )

            if not client_id or not client_secret:
                return respond(
                    400,
                    self._error_body(
                        "invalid_request", "client_id and client_secret are required"),
                    reason="Missing client_id or client_secret",
                )

            client = (
                request.env["ifmis.api.client"]
                .sudo()
                .search([("client_id", "=", client_id), ("active", "=", True)], limit=1)
            )

            # The caller always gets a generic "invalid_client"; the specific
            # reason is only stored in the audit log.
            reject_reason = None
            if not client:
                reject_reason = "Unknown or inactive client_id"
            elif not client.client_secret_hash:
                reject_reason = "Client has no secret configured"
            elif not client._check_secret(client_secret):
                reject_reason = "Client secret mismatch"

            if reject_reason:
                _logger.info("Rejected token request for client_id=%s", client_id)
                return respond(
                    401, self._error_body("invalid_client"), reason=reject_reason)

            validator = (
                request.env["auth.jwt.validator"]
                .sudo()
                .search([("name", "=", JWT_VALIDATOR_NAME)], limit=1)
            )
            if not validator:
                _logger.error(
                    "auth.jwt.validator named %r not found. Create it under "
                    "Settings > Technical > Auth JWT Validators first.",
                    JWT_VALIDATOR_NAME,
                )
                return respond(
                    500,
                    self._error_body("server_error", "JWT validator not configured"),
                    reason="auth.jwt.validator %r not found" % JWT_VALIDATOR_NAME,
                )

            expire_param = (
                request.env["ir.config_parameter"]
                .sudo()
                .get_param(TOKEN_EXPIRE_SECONDS_PARAM_KEY, DEFAULT_TOKEN_EXPIRE_SECONDS)
            )
            try:
                expire = int(expire_param)
                if expire <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                _logger.warning(
                    "Invalid value %r for system parameter %r, falling back to %s",
                    expire_param, TOKEN_EXPIRE_SECONDS_PARAM_KEY,
                    DEFAULT_TOKEN_EXPIRE_SECONDS,
                )
                expire = DEFAULT_TOKEN_EXPIRE_SECONDS

            token = validator._encode(
                {"client_id": client_id},
                secret=validator.secret_key,
                expire=expire,
            )

            return respond(
                200,
                {
                    "access_token": token,
                    "token_type": "Bearer",
                    "expires_in": expire,
                },
                # what gets stored in the audit log: NEVER the real token
                audit_body={
                    "access_token": REDACTED,
                    "token_type": "Bearer",
                    "expires_in": expire,
                },
            )

        except Exception as exc:
            # Returned (not re-raised) so the audit row is committed.
            # Details go to the server log; the caller gets nothing internal.
            _logger.exception("Error processing OAuth token request")
            return respond(
                500, self._error_body("server_error"),
                reason="Unhandled %s" % type(exc).__name__,
            )

    # ------------------------------------------------------------------
    # Audit helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clip(value, length):
        return str(value)[:length] if value else None

    @staticmethod
    def _safe_headers():
        """Request headers with credentials removed."""
        return {
            key: (REDACTED if key.lower() in _SENSITIVE_HEADERS else value)
            for key, value in request.httprequest.headers.items()
        }

    def _audit_start(self, trace_id, payload):
        """Create the common audit record. Never blocks the token request:
        if the audit service fails, it is logged and the request goes on."""
        try:
            return ApiAuditService.start(
                # public user cannot create audit rows -> superuser env
                request.env(su=True),
                integration="other",
                direction="inbound",
                api_name="TOKEN_GENERATION",
                endpoint="/api/v1/ifmis/oauth/token",
                http_method="POST",
                request_headers=self._safe_headers(),
                request_payload=payload,
                trace_id=trace_id,
                idempotency_key=request.httprequest.headers.get("Idempotency-Key"),
                request_ip=request.httprequest.remote_addr,
            )
        except Exception:
            _logger.exception("Could not start API audit log for token request")
            return None

    def _audit_complete(self, audit_log, start_time, status, body, reason=None):
        if not audit_log:
            return
        try:
            ApiAuditService.complete(
                audit_log, start_time, status, body,
                error_message=reason,
            )
        except Exception:
            _logger.exception("Could not complete API audit log for token request")

    def _respond(self, audit_log, start_time, trace_id, status, body,
                 reason=None, audit_body=None):
        """Complete the audit record, then build the HTTP response."""
        self._audit_complete(
            audit_log, start_time, status,
            audit_body if audit_body is not None else body,
            reason=reason,
        )
        return Response(
            json.dumps(body),
            content_type="application/json",
            status=status,
            headers=[("X-Correlation-ID", trace_id)],
        )

    @staticmethod
    def _error_body(error, description=None):
        body = {"error": error}
        if description:
            body["error_description"] = description
        return body