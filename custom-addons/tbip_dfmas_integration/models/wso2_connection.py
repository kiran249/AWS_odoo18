import logging
import requests
from datetime import datetime, timedelta

from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class Wso2Connection(models.Model):
    _name = 'wso2.connection'
    _description = 'WSO2 API Gateway Connection'

    name = fields.Char(string='Name', required=True)
    active = fields.Boolean(string='Active', default=True)
    base_url = fields.Char(
        string='Base URL',
        help='e.g. https://wso2-gateway.example.com',
        required=True,
    )
    token_url = fields.Char(
        string='Token URL',
        help='e.g. https://wso2-gateway.example.com/oauth2/token',
        required=True,
    )
    client_id = fields.Char(string='Client ID', required=True)
    client_secret = fields.Char(string='Client Secret', required=True)
    timeout_seconds = fields.Integer(string='Timeout (seconds)', default=30)

    # Token fields — managed automatically, not edited by user
    access_token = fields.Char(string='Access Token', readonly=True)
    token_expiry = fields.Datetime(string='Token Expiry', readonly=True)

    # Status fields
    last_connection_status = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed'),
    ], string='Last Connection Status', readonly=True)
    last_connection_date = fields.Datetime(
        string='Last Connection Date', readonly=True
    )

    # ─────────────────────────────────────────────────────────────────
    #  TEST CONNECTION BUTTON
    # ─────────────────────────────────────────────────────────────────
    def action_test_connection(self):
        """
        Called from the UI button.
        Fetches a fresh token from WSO2 using Client Credentials grant,
        updates status fields, and shows a notification.
        """
        self.ensure_one()

        # Basic field validation before making any HTTP call
        self._validate_config()

        try:
            token, expiry = self._fetch_token()

            # Save token and mark success
            self.sudo().write({
                'access_token':           token,
                'token_expiry':           expiry,
                'last_connection_status': 'success',
                'last_connection_date':   fields.Datetime.now(),
            })

            _logger.info(
                "WSO2 [%s] connection test SUCCESS | token_expiry=%s",
                self.name, expiry
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Connection Successful'),
                    'message': _(
                        "✅ Connected to WSO2 successfully.\n"
                        "Token valid until: %s"
                    ) % expiry.strftime('%Y-%m-%d %H:%M:%S'),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except UserError:
            raise  # already formatted — let it bubble up

        except requests.exceptions.ConnectTimeout:
            return self._fail(_(
                "Connection timed out after %d seconds.\n"
                "Check that the Token URL is reachable and the timeout setting is sufficient."
            ) % self.timeout_seconds)

        except requests.exceptions.ConnectionError as e:
            return self._fail(_(
                "Could not reach the WSO2 server.\n"
                "Check the Token URL and network connectivity.\n\nDetail: %s"
            ) % str(e))

        except requests.exceptions.HTTPError as e:
            return self._fail(_(
                "WSO2 returned an HTTP error: %s"
            ) % str(e))

        except Exception as e:
            _logger.exception("WSO2 [%s] unexpected error during test_connection", self.name)
            return self._fail(_(
                "Unexpected error: %s"
            ) % str(e))

    # ─────────────────────────────────────────────────────────────────
    #  FETCH TOKEN  (Client Credentials Grant)
    # ─────────────────────────────────────────────────────────────────
    def _fetch_token(self):
        """
        POST to WSO2 token endpoint using OAuth2 Client Credentials.
        Returns (access_token_str, expiry_datetime).
        Raises UserError with a clear message on any failure.
        """
        _logger.info("WSO2 [%s] fetching token from %s", self.name, self.token_url)

        try:
            response = requests.post(
                self.token_url,
                data={
                    'grant_type':    'client_credentials',
                    'client_id':     self.client_id,
                    'client_secret': self.client_secret,
                },
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
                timeout=self.timeout_seconds or 30,
                verify=True,  # set to False only for self-signed certs in dev
            )
        except requests.exceptions.ConnectTimeout:
            raise
        except requests.exceptions.ConnectionError:
            raise

        # ── Handle HTTP error responses ────────────────────────────
        if response.status_code == 401:
            raise UserError(_(
                "❌ Authentication failed (401).\n"
                "The Client ID or Client Secret is incorrect.\n\n"
                "Token URL: %s"
            ) % self.token_url)

        if response.status_code == 400:
            raise UserError(_(
                "❌ Bad request (400).\n"
                "The Token URL or grant type may be misconfigured.\n\n"
                "Response: %s"
            ) % response.text[:300])

        if response.status_code == 403:
            raise UserError(_(
                "❌ Forbidden (403).\n"
                "This client is not authorised to use the Client Credentials grant."
            ))

        if not response.ok:
            raise UserError(_(
                "❌ WSO2 returned HTTP %d.\n\nResponse: %s"
            ) % (response.status_code, response.text[:300]))

        # ── Parse token response ───────────────────────────────────
        try:
            data = response.json()
        except ValueError:
            raise UserError(_(
                "❌ WSO2 returned a non-JSON response.\n\nRaw: %s"
            ) % response.text[:300])

        access_token = data.get('access_token')
        if not access_token:
            raise UserError(_(
                "❌ Token response did not contain 'access_token'.\n\nResponse: %s"
            ) % str(data)[:300])

        # expires_in is in seconds; default to 3600 (1 hour) if missing
        expires_in = int(data.get('expires_in', 3600))
        expiry = datetime.utcnow() + timedelta(seconds=expires_in)

        _logger.info(
            "WSO2 [%s] token obtained | expires_in=%ds | expiry=%s",
            self.name, expires_in, expiry
        )

        return access_token, expiry

    # ─────────────────────────────────────────────────────────────────
    #  GET VALID TOKEN  (reuse or refresh automatically)
    # ─────────────────────────────────────────────────────────────────
    def get_valid_token(self):
        """
        Call this from any code that needs to make a WSO2 API call.
        Returns a valid Bearer token string, refreshing it if expired.

        Usage:
            connection = self.env['wso2.connection'].sudo().search(
                [('active', '=', True)], limit=1
            )
            token = connection.get_valid_token()
            headers = {'Authorization': f'Bearer {token}'}
        """
        self.ensure_one()

        # Refresh if no token or token expires within next 60 seconds
        buffer = timedelta(seconds=60)
        needs_refresh = (
            not self.access_token
            or not self.token_expiry
            or self.token_expiry <= datetime.utcnow() + buffer
        )

        if needs_refresh:
            _logger.info("WSO2 [%s] token missing or expiring — refreshing...", self.name)
            token, expiry = self._fetch_token()
            self.sudo().write({
                'access_token': token,
                'token_expiry': expiry,
            })
            return token

        return self.access_token

    # ─────────────────────────────────────────────────────────────────
    #  HELPERS
    # ─────────────────────────────────────────────────────────────────
    def _validate_config(self):
        """Raise UserError if required fields are missing before any HTTP call."""
        missing = []
        if not self.token_url:
            missing.append('Token URL')
        if not self.client_id:
            missing.append('Client ID')
        if not self.client_secret:
            missing.append('Client Secret')
        if missing:
            raise UserError(_(
                "The following required fields are empty:\n%s\n\n"
                "Please fill them in before testing the connection."
            ) % '\n'.join(f'  • {f}' for f in missing))

    def _fail(self, message):
        """
        Mark connection as failed, log it, and return a warning notification.
        Does NOT raise — so the record is still saved with 'failed' status.
        """
        self.sudo().write({
            'last_connection_status': 'failed',
            'last_connection_date':   fields.Datetime.now(),
        })
        _logger.error("WSO2 [%s] connection FAILED: %s", self.name, message)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Connection Failed'),
                'message': message,
                'type': 'danger',
                'sticky': True,  # keep visible so user can read the error
            }
        }