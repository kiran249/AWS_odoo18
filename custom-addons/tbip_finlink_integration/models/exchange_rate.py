import logging
import math
import time
import uuid

from datetime import datetime
from decimal import Decimal, InvalidOperation

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService


_logger = logging.getLogger(__name__)


FINLINK_RATE_ENDPOINT = "/StatementGatewayService/api/rate"
FINLINK_SUCCESS_CODE = "00"


# ============================================================
# HELPER METHODS
# ============================================================

def _as_text(value):
    """Convert a value into a trimmed string."""
    if value is None:
        return ""

    return str(value).strip()


def _parse_rate_date(value):
    """
    Convert FinLink date_rate into an Odoo date.

    Expected FinLink format: YYYYMMDD
    Example: 20251111
    """
    value = _as_text(value)

    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise ValidationError(
            _("FinLink returned an invalid date_rate: %s") % value
        )


def _parse_rate_value(value, currency_code, rate_type):
    """Validate and convert a FinLink rate into a numeric value."""

    if value is None or _as_text(value) == "":
        raise ValidationError(
            _(
                "FinLink did not return the %(rate_type)s rate "
                "for currency %(currency)s."
            )
            % {
                "rate_type": rate_type,
                "currency": currency_code,
            }
        )

    try:
        decimal_value = Decimal(_as_text(value))
    except (InvalidOperation, ValueError):
        raise ValidationError(
            _(
                "FinLink returned an invalid %(rate_type)s rate "
                "for currency %(currency)s: %(value)s"
            )
            % {
                "rate_type": rate_type,
                "currency": currency_code,
                "value": value,
            }
        )

    if not decimal_value.is_finite():
        raise ValidationError(
            _(
                "FinLink returned a non-finite %(rate_type)s rate "
                "for currency %(currency)s."
            )
            % {
                "rate_type": rate_type,
                "currency": currency_code,
            }
        )

    rate = float(decimal_value)

    if not math.isfinite(rate):
        raise ValidationError(
            _("The exchange rate is outside the supported numeric range.")
        )

    if rate <= 0:
        raise ValidationError(
            _(
                "The %(rate_type)s rate for currency %(currency)s "
                "must be greater than zero."
            )
            % {
                "rate_type": rate_type,
                "currency": currency_code,
            }
        )

    return rate


# ============================================================
# TEMPORARY EXCHANGE RATE MODEL
# ============================================================

class FinLinkExchangeRate(models.Model):
    _name = "finlink.exchange.rate.staging"
    _description = "FinLink Exchange Rate Staging"
    _order = "date_rate desc, currency_code, rate_type"

    # --------------------------------------------------------
    # EXCHANGE RATE INFORMATION
    # --------------------------------------------------------

    country = fields.Char(
        string="Country",
        required=True,
        index=True,
    )

    date_rate = fields.Date(
        string="Effective Date",
        required=True,
        index=True,
    )

    currency = fields.Char(
        string="Currency",
        required=True,
    )

    currency_code = fields.Char(
        string="Currency Code",
        required=True,
        index=True,
    )

    bank_rate = fields.Char(
        string="Bank Rate",
        required=True,
    )

    rate_type = fields.Selection(
        [
            ("buy", "Buy Rate"),
            ("sell", "Sell Rate"),
        ],
        string="Rate Type",
        required=True,
        index=True,
    )

    rate = fields.Float(
        string="Exchange Rate",
        required=True,
        digits=(16, 6),
    )

    # --------------------------------------------------------
    # INTEGRATION INFORMATION
    # --------------------------------------------------------

    xref = fields.Char(
        string="Request Reference",
        required=True,
        index=True,
        copy=False,
    )

    last_response_code = fields.Char(
        string="FinLink Response Code",
        copy=False,
    )

    last_response_description = fields.Char(
        string="FinLink Response Description",
        copy=False,
    )

    last_updated_at = fields.Datetime(
        string="Last Updated At",
        copy=False,
    )

    # --------------------------------------------------------
    # UNIQUENESS
    # --------------------------------------------------------

    _sql_constraints = [
        (
            "finlink_exchange_rate_unique",
            "unique(currency_code, date_rate, rate_type)",
            (
                "An exchange rate already exists for this "
                "currency, effective date, and rate type."
            ),
        ),
    ]

    # ========================================================
    # ON-DEMAND ACTION
    # ========================================================

    @api.model
    def action_fetch_exchange_rates(self):
        """
        Fetch exchange rates from FinLink on demand.

        This method can be called from an Odoo button or
        from an Odoo shell.
        """
        result = self.sudo()._fetch_exchange_rates_from_finlink()

        if not result:
            raise UserError(
                _(
                    "Exchange rate retrieval did not complete successfully. "
                    "Please check the API audit log and server logs."
                )
            )

        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }

    # ========================================================
    # DAILY SCHEDULER
    # ========================================================

    @api.model
    def cron_fetch_finlink_exchange_rates(self):
        """
        Daily scheduled exchange-rate retrieval.

        Skip Saturday and Sunday.
        Public holidays are not checked by this implementation.
        """
        today = fields.Date.context_today(self)

        # Monday = 0, Sunday = 6.
        if today.weekday() >= 5:
            _logger.info("FinLink exchange-rate retrieval skipped because %s is a weekend.",today,)
            return

        result = self.sudo()._fetch_exchange_rates_from_finlink()

        if not result:
            _logger.error("Scheduled FinLink exchange-rate retrieval failed for %s.",today,)

    # ========================================================
    # MAIN API RETRIEVAL METHOD
    # ========================================================

    @api.model
    def _fetch_exchange_rates_from_finlink(self):
        """
        Call FinLink's exchange-rate API and save the returned rates.

        Temporary storage:
            finlink.exchange.rate.staging

        Later, replace _save_exchange_rate_rows() with the logic
        required by the actual IFMIS exchange-rate model.
        """

        # ----------------------------------------------------
        # 1. GET FINLINK CONFIGURATION
        # ----------------------------------------------------

        config = self.env["integration.configuration"].sudo().search([("code", "=", "finlink"),("active", "=", True),],limit=1,)

        if not config:
            _logger.error("FinLink exchange-rate retrieval failed: no active FinLink configuration was found.")
            return False

        if not config.base_url:
            _logger.error("FinLink exchange-rate retrieval failed: the FinLink base URL is empty.")
            return False

        # ----------------------------------------------------
        # 2. GENERATE REQUEST REFERENCE
        # ----------------------------------------------------

        xref = "%s-%s" % (fields.Datetime.now().strftime("%Y%m%d%H%M%S"),uuid.uuid4().hex[:12].upper(),)

        payload = {"xRef": xref,}

        # ----------------------------------------------------
        # 3. PREPARE REQUEST
        # ----------------------------------------------------

        url = (config.base_url.rstrip("/")+ FINLINK_RATE_ENDPOINT)

        trace_id = str(uuid.uuid4())

        start_time = time.perf_counter()

        audit_log = None

        # Start the audit record before obtaining the token so
        # token acquisition failures can also be audited.
        audit_log = ApiAuditService.start(
            self.env,
            integration="finlink",
            direction="outbound",
            api_name="Exchange Rate Retrieval",
            endpoint=url,
            http_method="POST",
            request_headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Access-token": "[REDACTED]",
            },
            request_payload=payload,
            trace_id=trace_id,
            model_name=self._name,
            record_reference=xref,
        )

        # ----------------------------------------------------
        # 4. GET ACCESS TOKEN
        # ----------------------------------------------------

        try:
            access_token = config.get_access_token()

            if not access_token:
                raise UserError(_("FinLink did not provide a valid access token."))

        except Exception as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                401,
                error_message=str(exc),
            )
            _logger.exception("Could not obtain the FinLink access token.")
            return False

        headers = {
            "Access-token": access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        # ----------------------------------------------------
        # 5. CALL FINLINK API
        # ----------------------------------------------------

        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=config.timeout_seconds or 30,
                verify=config.ssl_verify,
            )

        except requests.exceptions.Timeout as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                504,
                error_message=str(exc),
            )

            _logger.warning("FinLink exchange-rate request timed out: %s",exc,)
            return False

        except requests.exceptions.RequestException as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                503,
                error_message=str(exc),
            )

            _logger.warning("FinLink exchange-rate request failed: %s",exc,)
            return False

        # ----------------------------------------------------
        # 6. PARSE RESPONSE
        # ----------------------------------------------------

        try:
            result = response.json()

        except ValueError:
            result = {"raw_response": response.text or "",}

            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message="FinLink returned an invalid JSON response.",
            )

            _logger.error("FinLink returned invalid JSON. HTTP status: %s",response.status_code,)
            return False

        if not isinstance(result, dict):
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload={"raw_response": response.text or "",},
                error_message="FinLink response must be a JSON object.",
            )

            _logger.error("FinLink returned an unexpected response structure.")
            return False

        # ----------------------------------------------------
        # 7. CHECK HTTP STATUS
        # ----------------------------------------------------

        if not 200 <= response.status_code < 300:
            response_description = (
                _as_text(result.get("responseDesc"))
                or "FinLink returned HTTP %s" % response.status_code
            )

            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message=response_description,
            )

            _logger.error(
                "FinLink exchange-rate API returned HTTP %s: %s",
                response.status_code,
                response_description,
            )
            return False

        # ----------------------------------------------------
        # 8. CHECK BUSINESS RESPONSE CODE
        # ----------------------------------------------------

        response_code = _as_text(result.get("responseCode"))

        response_description = _as_text(result.get("responseDesc"))

        if response_code != FINLINK_SUCCESS_CODE:
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message=(
                    response_description
                    or "FinLink returned responseCode %s" % response_code
                ),
            )

            _logger.error(
                "FinLink exchange-rate retrieval failed. "
                "Response code: %s; description: %s",
                response_code,
                response_description,
            )
            return False

        # ----------------------------------------------------
        # 9. VALIDATE DATA ARRAY
        # ----------------------------------------------------

        rate_rows = result.get("data")

        if not isinstance(rate_rows, list):
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message=(
                    "Malformed FinLink response: data must be an array."
                ),
            )

            _logger.error(
                "FinLink exchange-rate response has no valid data array."
            )
            return False

        if not rate_rows:
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message="FinLink returned no exchange-rate data.",
            )

            _logger.warning(
                "FinLink returned no exchange rates."
            )
            return False

        # ----------------------------------------------------
        # 10. SAVE THE RECEIVED RATES
        # ----------------------------------------------------

        try:
            with self.env.cr.savepoint():

                saved_count = self._save_exchange_rate_rows(
                    rate_rows=rate_rows,
                    xref=xref,
                    response_code=response_code,
                    response_description=response_description,
                )

            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
            )

            _logger.info(
                "FinLink exchange-rate retrieval completed. "
                "xRef=%s; received rows=%s; saved rate records=%s.",
                xref,
                len(rate_rows),
                saved_count,
            )

            return True

        except Exception as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                500,
                response_payload=result,
                error_message=str(exc),
            )

            _logger.exception(
                "Could not save FinLink exchange rates. xRef=%s",
                xref,
            )
            return False

    # ========================================================
    # VALIDATE AND SAVE EXCHANGE RATE ROWS
    # ========================================================

    @api.model
    def _save_exchange_rate_rows(
        self,
        rate_rows,
        xref,
        response_code,
        response_description,
    ):
        """
        Validate each rate row and create/update buy and sell rates.

        This is the main method to adapt when the actual IFMIS
        exchange-rate model is identified.
        """

        saved_count = 0

        for index, row in enumerate(rate_rows, start=1):

            if not isinstance(row, dict):
                raise ValidationError(_("FinLink rate row %s must be a JSON object.") % index)

            # ------------------------------------------------
            # VALIDATE REQUIRED FIELDS
            # ------------------------------------------------

            country = _as_text(row.get("country"))
            currency = _as_text(row.get("currency"))
            currency_code = _as_text(row.get("currency_code"))
            bank_rate = _as_text(row.get("bank_rate"))
            date_rate_value = _as_text(row.get("date_rate"))

            required_fields = {
                "country": country,
                "currency": currency,
                "currency_code": currency_code,
                "bank_rate": bank_rate,
                "date_rate": date_rate_value,
            }

            missing_fields = [
                field_name
                for field_name, value in required_fields.items()
                if not value
            ]

            if missing_fields:
                raise ValidationError(
                    _(
                        "FinLink rate row %(row)s is missing required "
                        "fields: %(fields)s"
                    )
                    % {
                        "row": index,
                        "fields": ", ".join(missing_fields),
                    }
                )

            date_rate = _parse_rate_date(date_rate_value)

            # ------------------------------------------------
            # PREPARE BUY AND SELL RATE RECORDS
            # ------------------------------------------------

            rate_values = [
                (
                    "buy",
                    _parse_rate_value(
                        row.get("buy_rate"),
                        currency_code,
                        "buy",
                    ),
                ),
                (
                    "sell",
                    _parse_rate_value(
                        row.get("sell_rate"),
                        currency_code,
                        "sell",
                    ),
                ),
            ]

            for rate_type, rate_value in rate_values:

                # --------------------------------------------
                # CHECK EXISTING RATE
                # --------------------------------------------

                existing_rate = self.sudo().search(
                    [
                        ("currency_code", "=", currency_code),
                        ("date_rate", "=", date_rate),
                        ("rate_type", "=", rate_type),
                    ],
                    limit=1,
                )

                values = {
                    "country": country,
                    "date_rate": date_rate,
                    "currency": currency,
                    "currency_code": currency_code,
                    "bank_rate": bank_rate,
                    "rate_type": rate_type,
                    "rate": rate_value,
                    "xref": xref,
                    "last_response_code": response_code,
                    "last_response_description": response_description,
                    "last_updated_at": fields.Datetime.now(),
                }

                # --------------------------------------------
                # CREATE OR UPDATE
                # --------------------------------------------

                if existing_rate:
                    # Update the existing rate instead of creating
                    # a duplicate for the same currency/date/type.
                    existing_rate.write(values)

                    _logger.info(
                        "Updated FinLink %s rate for %s on %s.",
                        rate_type,
                        currency_code,
                        date_rate,
                    )

                else:
                    self.sudo().create(values)

                    _logger.info(
                        "Created FinLink %s rate for %s on %s.",
                        rate_type,
                        currency_code,
                        date_rate,
                    )

                saved_count += 1

        return saved_count