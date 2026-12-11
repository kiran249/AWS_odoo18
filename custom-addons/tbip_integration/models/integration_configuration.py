import base64
import logging
import time
import uuid
from datetime import timedelta

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)

# Preserves exactly what DMFAS was using before this change, as the
# default for the new generic 'scope' field below - so existing DMFAS
# records keep working with zero manual data changes.
_LEGACY_DMFAS_SCOPE = "integration.monitor.read dmfas.ifmis.write ifmis.dmfas.write"


class IntegrationConfiguration(models.Model):
    _name = 'integration.configuration'
    _description = 'Integration Configuration'

    name = fields.Char(required=True)

    code = fields.Selection([
        ('dmfas', 'DMFAS'),
        ('finlink', 'FinLink'),
        ('taxris', 'TaxRis'),
        ('asycuda', 'Asycuda')])

    active = fields.Boolean(default=True)

    base_url = fields.Char(required=True)

    token_url = fields.Char(required=True)

    client_id = fields.Char(string="Consumer Key", required=True)

    client_secret = fields.Char(string="Consumer Secret", required=True)

    access_token = fields.Char(readonly=True)

    token_expiry = fields.Datetime(readonly=True)

    timeout_seconds = fields.Integer(default=30)

    scope = fields.Char(
        string="OAuth2 Scope",
        default=_LEGACY_DMFAS_SCOPE,
        help="Space-separated OAuth2 scope string sent in the "
             "client_credentials token request. For 'taxris', this is "
             "overridden automatically by combining the Bill Inquiry "
             "and Collection Confirmation scope fields instead - this "
             "field is only used directly for other integration codes.",
    )

    ssl_verify = fields.Boolean(
        string="Verify SSL/TLS Certificate",
        default=True,
        help="Keep enabled (True) in any real environment. Only "
             "disable for local/dev testing against a self-signed "
             "certificate, never in UAT/Production.",
    )

    last_connection_status = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed')])

    last_connection_date = fields.Datetime()

    finance_advisor_id = fields.Many2one('res.users', string='Finance Advisor')

    # ─────────────────────────────────────────────────────────────────
    #  Resolve the OAuth scope to request, per integration
    # ─────────────────────────────────────────────────────────────────
    def _get_oauth_scope(self):
        """
        Returns the scope string to send in the token request.

        'taxris' is special-cased: the Outbound API Consumption Guide
        confirms two distinct scopes (taxris.bill.read for Bill Inquiry,
        taxris.collection.write for Collection Confirmation) and its own
        example (Section 2.1) requests BOTH together in a single token
        call - so for taxris we combine the two scope fields defined on
        the TaxRIS extension model (bill_inquiry_scope /
        collection_confirmation_scope) rather than using the generic
        'scope' field.

        Every other integration (dmfas, asycuda, finlink) just uses the
        generic 'scope' field, which defaults to DMFAS's previous
        hardcoded value so nothing breaks for existing records.
        """
        self.ensure_one()

        if self.code == 'taxris':
            parts = [
                getattr(self, 'bill_inquiry_scope', None),
                getattr(self, 'collection_confirmation_scope', None),
            ]
            combined = " ".join(filter(None, parts))
            if combined:
                return combined
            _logger.warning(
                "integration.configuration (code='taxris'): "
                "bill_inquiry_scope/collection_confirmation_scope are "
                "both empty - falling back to the generic 'scope' "
                "field. Set those two fields to the confirmed TaxRIS "
                "scopes (taxris.bill.read / taxris.collection.write)."
            )

        return self.scope or _LEGACY_DMFAS_SCOPE

    # ─────────────────────────────────────────────────────────────────
    #  Redaction helpers - NOTHING secret ever reaches the audit table
    #  or the server log: not the Basic auth header (client_id:secret),
    #  not the access_token in the response.
    # ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _redact_token_request_headers(headers):
        redacted = dict(headers)
        if "Authorization" in redacted:
            redacted["Authorization"] = "Basic ***redacted***"
        return redacted

    @staticmethod
    def _redact_token_request_body(data):
        # grant_type and scope are not secret and are useful to see in
        # the audit trail; client_id/client_secret never appear in this
        # dict in the first place (they're only in the Basic auth
        # header), so there's nothing else to strip here - kept as a
        # named step so future fields added to `data` get reviewed
        # before being audited, rather than silently included.
        return dict(data)

    @staticmethod
    def _redact_token_response(result):
        if not isinstance(result, dict):
            return result
        redacted = dict(result)
        if "access_token" in redacted:
            redacted["access_token"] = "***redacted***"
        if "refresh_token" in redacted:
            redacted["refresh_token"] = "***redacted***"
        return redacted

    # ─────────────────────────────────────────────────────────────────
    #  Get Access Token
    # ─────────────────────────────────────────────────────────────────
    def _generate_access_token(self):
        self.ensure_one()

        credentials = f"{self.client_id}:{self.client_secret}"
        encoded = base64.b64encode(credentials.encode()).decode()

        headers = {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/x-www-form-urlencoded",
        }

        data = {
            "grant_type": "client_credentials",
            "scope": self._get_oauth_scope(),
        }

        # --------------------------------------------------------
        # AUDIT: every token request, same as every other outbound
        # call, gets a start()/complete() pair. No Correlation-ID
        # header is part of the OAuth2 token spec, so a trace_id is
        # generated locally just for audit/log correlation purposes.
        # --------------------------------------------------------
        trace_id = str(uuid.uuid4())
        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration=self.code,
            direction="outbound",
            api_name="OAuth2 Token",
            endpoint=self.token_url,
            http_method="POST",
            request_headers=self._redact_token_request_headers(headers),
            request_payload=self._redact_token_request_body(data),
            trace_id=trace_id,
            model_name="integration.configuration",
            record_id=self.id,
        )

        try:
            response = requests.post(
                self.token_url,
                headers=headers,
                data=data,
                timeout=self.timeout_seconds or 30,
                verify=self.ssl_verify,
            )
            _logger.info(
                "Token response for integration '%s' (code=%s): HTTP %s",
                self.name, self.code, response.status_code,
            )

        except requests.exceptions.ConnectTimeout as e:
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(e))
            raise UserError(_("Connection Timeout while contacting WSO2."))

        except requests.exceptions.ConnectionError as e:
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(e))
            raise UserError(_("Cannot connect to WSO2.\n\n%s") % e)

        except Exception as e:
            ApiAuditService.complete(audit_log, start_time, 500, error_message=str(e))
            raise UserError(str(e))

        if response.status_code != 200:
            # Safe to store response.text here: a non-200 token response
            # does not contain a valid access_token to leak, just an
            # OAuth error description (e.g. invalid_scope, invalid_client).
            ApiAuditService.complete(
                audit_log, start_time, response.status_code,
                response_payload={"raw_response": response.text or ""},
                error_message="WSO2 token request failed (HTTP %s)" % response.status_code,
            )
            raise UserError(
                _("WSO2 returned:\n%s") % response.text
            )

        result = response.json()

        expiry = fields.Datetime.now() + timedelta(
            seconds=result.get("expires_in", 3600)
        )

        self.write({
            "access_token": result["access_token"],
            "token_expiry": expiry,
            "last_connection_status": "success",
            "last_connection_date": fields.Datetime.now(),
        })

        # access_token/refresh_token redacted before this ever reaches
        # the audit table - only non-secret fields like token_type and
        # expires_in are stored as-is.
        ApiAuditService.complete(
            audit_log, start_time, 200,
            response_payload=self._redact_token_response(result),
        )

        return result["access_token"]

    def get_access_token(self):
        self.ensure_one()

        if (
            not self.access_token
            or not self.token_expiry
            or fields.Datetime.now() >= self.token_expiry
        ):
            return self._generate_access_token()

        return self.access_token

    def _token_expired(self):
        self.ensure_one()

        return (
            not self.access_token
            or not self.token_expiry
            or fields.Datetime.now() >= self.token_expiry
        )

    def action_test_connection(self):
        self.ensure_one()

        self.get_access_token()

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Success"),
                "message": _("Access Token generated successfully."),
                "type": "success",
            }
        }