import logging
import time
import uuid

from datetime import datetime, timedelta

import requests

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService


_logger = logging.getLogger(__name__)

FINLINK_STATEMENT_ENDPOINT = "/StatementGatewayService/api/data"
FINLINK_SUCCESS_CODE = "00"


def _as_text(value):
    """Convert API values to strings safely."""
    if value is None:
        return ""

    return str(value).strip()


def _parse_finlink_date(value, field_label):
    """Convert a FinLink date into an Odoo date."""
    value = _as_text(value)

    for date_format in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue

    raise ValidationError(
        _("FinLink returned an invalid %s: %s")
        % (field_label, value)
    )


class AccountJournal(models.Model):
    _inherit = "account.journal"

    # ============================================================
    # DAILY SCHEDULER
    # ============================================================

    @api.model
    def cron_fetch_finlink_bank_statements(self):
        """
        Fetch the previous day's bank statement
        for every configured bank journal.
        """

        config = self.env["integration.configuration"].sudo().search([("code", "=", "finlink"),("active", "=", True),],limit=1,)
        if not config:
            _logger.error("FinLink bank statement scheduler skipped: no active FinLink configuration.")
            return

        # Fetch the previous calendar day's statement.
        statement_date = fields.Date.today() - timedelta(days=1)

        journals = self.sudo().search([("type", "=", "bank"),("active", "=", True),])

        for journal in journals:
            try:
                # Validate the bank account.
                if (not journal.bank_account_id or not journal.bank_account_id.acc_number):
                    _logger.warning("Skipping bank journal %s: bank account number is not configured.",journal.display_name,)
                    continue

                # The journal code is used as the FinLink bank ID.
                if not journal.code:
                    _logger.warning("Skipping bank journal %s: journal code is empty.",journal.display_name,)
                    continue

                # Use journal currency, or company currency.
                currency = (journal.currency_id or journal.company_id.currency_id)

                if not currency:
                    _logger.warning("Skipping bank journal %s: no currency is configured.",journal.display_name,)
                    continue

                self._finlink_fetch_statement_for_journal(
                    config=config,
                    journal=journal,
                    statement_date=statement_date,
                    currency=currency,
                )

            except Exception:
                # A failure for one bank must not stop other banks.
                _logger.exception("FinLink bank statement fetch failed for journal %s and date %s.",journal.display_name,statement_date,)

    # ============================================================
    # FETCH STATEMENT FROM FINLINK
    # ============================================================

    @api.model
    def _finlink_fetch_statement_for_journal(
        self,
        config,
        journal,
        statement_date,
        currency,):
        print("statement======================================")
        Statement = self.env["account.bank.statement"].sudo()

        account_number = (journal.bank_account_id.acc_number or "").strip()

        currency_code = currency.name

        # --------------------------------------------------------
        # CHECK WHETHER THIS STATEMENT WAS ALREADY IMPORTED
        # --------------------------------------------------------

        existing_statement = Statement.search(
            [
                ("company_id", "=", journal.company_id.id),
                ("finlink_bank_account", "=", account_number),
                ("finlink_statement_date", "=", statement_date),
                ("finlink_currency_code", "=", currency_code),
            ],
            limit=1,
        )

        if existing_statement:
            print("existing===============================",existing_statement)
            _logger.info(
                "FinLink statement already exists. "
                "Skipping journal=%s account=%s date=%s currency=%s.",
                journal.display_name,
                account_number,
                statement_date,
                currency_code,
            )
            return existing_statement

        # --------------------------------------------------------
        # BUILD REQUEST PAYLOAD
        # --------------------------------------------------------

        request_reference = "IFMIS-%s-%s-%s" % (
            journal.id,
            statement_date.strftime("%Y%m%d"),
            uuid.uuid4().hex[:12].upper(),)

        payload = {
            "bank_id": journal.code,
            "statement_date": statement_date.strftime("%Y%m%d"),
            "bank_account": account_number,
            "currency_code": currency_code,
            "xRef": request_reference,
        }
        print("apyload========================",payload)

        # --------------------------------------------------------
        # PREPARE FINLINK API REQUEST
        # --------------------------------------------------------

        url = (config.base_url.rstrip("/") + FINLINK_STATEMENT_ENDPOINT)

        access_token = config.get_access_token()

        headers = {
            "Access-token": access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        # Mask the access token in the audit request headers.
        audit_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Access-token": "[REDACTED]",
        }

        trace_id = str(uuid.uuid4())

        start_time = time.perf_counter()

        audit_log = ApiAuditService.start(
            self.env,
            integration="finlink",
            direction="outbound",
            api_name="Bank Statement Request (FIN.P07)",
            endpoint=url,
            http_method="POST",
            request_headers=audit_headers,
            request_payload=payload,
            trace_id=trace_id,
            model_name="account.bank.statement",
            record_reference=request_reference,
        )

        # --------------------------------------------------------
        # SEND REQUEST TO FINLINK
        # --------------------------------------------------------

        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=config.timeout_seconds or 30,
                verify=config.ssl_verify,
            )
            print("Response==================================",response)

        except requests.exceptions.Timeout as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                504,
                error_message=str(exc),
            )

            _logger.warning("FinLink statement request timed out for %s: %s",journal.display_name,exc,)
            return False

        except requests.exceptions.RequestException as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                503,
                error_message=str(exc),
            )

            _logger.warning("FinLink statement request failed for %s: %s",journal.display_name,exc,)
            return False

        # --------------------------------------------------------
        # PARSE RESPONSE
        # --------------------------------------------------------

        try:
            result = response.json()
        except ValueError:
            result = {"raw_response": response.text or "",}
        
        print("result==============================",result)

        # --------------------------------------------------------
        # CHECK HTTP STATUS
        # --------------------------------------------------------

        if not 200 <= response.status_code < 300:
            message = (
                _as_text(result.get("responseDesc"))
                if isinstance(result, dict)
                else ""
            )

            message = (
                message
                or response.text
                or "FinLink returned HTTP %s" % response.status_code
            )

            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message=message,
            )

            _logger.warning(
                "FinLink returned HTTP %s for journal %s: %s",
                response.status_code,
                journal.display_name,
                message,
            )
            return False

        # The response must be a JSON object.
        if not isinstance(result, dict):
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload={
                    "raw_response": response.text,
                },
                error_message="FinLink response must be a JSON object.",
            )

            _logger.warning(
                "FinLink returned a non-object response for %s.",
                journal.display_name,
            )
            return False

        # --------------------------------------------------------
        # CHECK FINLINK BUSINESS RESPONSE CODE
        # --------------------------------------------------------

        response_code = _as_text(
            result.get("responseCode")
        )

        response_description = _as_text(
            result.get("responseDesc")
        )

        if response_code != FINLINK_SUCCESS_CODE:
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message=(
                    response_description
                    or "FinLink returned responseCode %s"
                    % response_code
                ),
            )

            _logger.warning(
                "FinLink business response for %s was %s: %s",
                journal.display_name,
                response_code,
                response_description,
            )
            return False

        # --------------------------------------------------------
        # READ STATEMENT HEADER
        # --------------------------------------------------------

        statement_data = result.get("data")

        if not isinstance(statement_data, dict):
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
            )

            _logger.info(
                "FinLink returned no statement data for journal=%s date=%s.",
                journal.display_name,
                statement_date,
            )
            return False

        # --------------------------------------------------------
        # READ TRANSACTION ITEMS
        # --------------------------------------------------------

        items = statement_data.get("items")

        if not isinstance(items, list):
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
                error_message=(
                    "Malformed FinLink response: "
                    "data.items must be an array."
                ),
            )

            _logger.warning(
                "FinLink response has malformed data.items for %s.",
                journal.display_name,
            )
            return False

        if not items:
            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
            )

            _logger.info(
                "FinLink returned zero transactions for journal=%s date=%s.",
                journal.display_name,
                statement_date,
            )
            return False

        # --------------------------------------------------------
        # CREATE STATEMENT AND TRANSACTION LINES
        # --------------------------------------------------------

        try:
            # If creating any transaction fails, roll back the
            # statement and all lines created in this savepoint.
            with self.env.cr.savepoint():

                statement = Statement.create({
                    "name": "FinLink %s %s" % (
                        journal.code,
                        statement_date.strftime("%Y%m%d"),
                    ),
                    "date": statement_date,
                    "journal_id": journal.id,
                    "company_id": journal.company_id.id,
                    "balance_start": 0.0,

                    "finlink_bank_account": account_number,
                    "finlink_statement_date": statement_date,
                    "finlink_currency_code": currency_code,
                    "finlink_request_reference": request_reference,
                    "finlink_response_code": response_code,
                    "finlink_response_description": response_description,
                })

                seen_txn_refs = set()

                for index, item in enumerate(items, start=1):

                    if not isinstance(item, dict):
                        raise ValidationError(
                            _(
                                "FinLink transaction item %s "
                                "must be a JSON object."
                            ) % index
                        )

                    # Unique transaction reference.
                    txn_ref = _as_text(item.get("txn_ref"))

                    if not txn_ref:
                        raise ValidationError(
                            _(
                                "FinLink transaction item %s "
                                "has no txn_ref."
                            ) % index
                        )

                    if txn_ref in seen_txn_refs:
                        raise ValidationError(
                            _(
                                "FinLink returned duplicate txn_ref %s "
                                "in one response."
                            ) % txn_ref
                        )

                    seen_txn_refs.add(txn_ref)

                    # Transaction amount.
                    amount_text = _as_text(
                        item.get("amount")
                    )

                    try:
                        amount = float(amount_text)
                    except (TypeError, ValueError):
                        raise ValidationError(
                            _(
                                "FinLink transaction %s has "
                                "an invalid amount: %s"
                            ) % (txn_ref, amount_text)
                        )

                    # Credit is positive; debit is negative.
                    sign = _as_text(
                        item.get("sign")
                    ).upper()

                    if sign not in ("C", "D"):
                        raise ValidationError(
                            _(
                                "FinLink transaction %s has "
                                "an invalid sign: %s"
                            ) % (txn_ref, sign)
                        )

                    signed_amount = (
                        abs(amount)
                        if sign == "C"
                        else -abs(amount)
                    )

                    # Parse transaction dates.
                    txn_date = _parse_finlink_date(
                        item.get("txn_date"),
                        "txn_date",
                    )

                    bank_date = _parse_finlink_date(
                        item.get("bank_date"),
                        "bank_date",
                    )

                    # Use the description as the payment reference.
                    payment_ref = (
                        _as_text(item.get("description"))
                        or txn_ref
                    )

                    # ------------------------------------------------
                    # PREVENT DUPLICATE TRANSACTION LINES
                    # ------------------------------------------------

                    existing_line = self.env[
                        "account.bank.statement.line"
                    ].sudo().search(
                        [
                            ("journal_id", "=", journal.id),
                            ("finlink_txn_ref", "=", txn_ref),
                        ],
                        limit=1,
                    )

                    if existing_line:
                        _logger.info(
                            "Skipping already imported FinLink "
                            "transaction %s for journal %s.",
                            txn_ref,
                            journal.display_name,
                        )
                        continue

                    # ------------------------------------------------
                    # CREATE BANK STATEMENT LINE
                    # ------------------------------------------------

                    self.env[
                        "account.bank.statement.line"
                    ].sudo().create({
                        "statement_id": statement.id,
                        "journal_id": journal.id,
                        "date": txn_date,
                        "payment_ref": payment_ref,
                        "amount": signed_amount,

                        "finlink_txn_ref": txn_ref,
                        "finlink_line_item": _as_text(
                            item.get("lineItem")
                        ),
                        "finlink_bank_date": bank_date,
                        "finlink_sign": sign,
                    })

            # ----------------------------------------------------
            # COMPLETE AUDIT LOG
            # ----------------------------------------------------

            ApiAuditService.complete(
                audit_log,
                start_time,
                response.status_code,
                response_payload=result,
            )

            _logger.info(
                "Imported %s FinLink transaction(s) for journal=%s "
                "statement_date=%s request_reference=%s.",
                len(items),
                journal.display_name,
                statement_date,
                request_reference,
            )

            return statement

        except Exception as exc:
            ApiAuditService.complete(
                audit_log,
                start_time,
                500,
                response_payload=result,
                error_message=str(exc),
            )

            _logger.exception(
                "Could not save FinLink statement for journal=%s date=%s.",
                journal.display_name,
                statement_date,
            )
            return False