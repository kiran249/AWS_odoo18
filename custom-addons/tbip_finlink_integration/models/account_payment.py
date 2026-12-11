import json
import logging
import time
import uuid

import requests

from odoo import fields, models, api, _
from odoo.exceptions import UserError
from odoo.tools import float_compare

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)

PARAM_PREFIX = "tbip_finlink."

FINLINK_ACCEPTED_CODES = {"110"}


class AccountPayment(models.Model):
    _inherit = "account.payment"


    finlink_status = fields.Char(string="Status")
    finlink_response_code = fields.Char(string="Response Code")
    finlink_response_message = fields.Char(string="Message")
    finlink_transaction_date = fields.Char(string="Transaction Date")

    finlink_reference = fields.Char(string="FinLink Reference", copy=False, readonly=True)
    finlink_batch_instruction_no = fields.Char(string="FinLink Batch Instruction No", copy=False, readonly=True)
    finlink_trace_id = fields.Char(string="FinLink Trace ID", copy=False, readonly=True)


    @staticmethod
    def _finlink_notification(notification_type, message, sticky=False):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("FinLink"),
                "message": message,
                "type": notification_type,
                "sticky": sticky or notification_type != "success",
            },
        }
    
    def _finlink_record_failure(self, message, http_status=None):
        self.write({
            "finlink_status": "Failed",
            "finlink_response_code": str(http_status) if http_status else False,
            "finlink_response_message": message,
        })
        return "danger", _("FinLink batch %s was NOT accepted.\n%s\n\nPress the button again to retry - the same ") % (self.name, message)


    @staticmethod
    def _finlink_text(value):
        if isinstance(value, models.BaseModel):
            return value.display_name or ""
        return str(value) if value else ""

    def _finlink_param(self, key, default=None):
        value = self.env["ir.config_parameter"].sudo().get_param(PARAM_PREFIX + key)
        return (value or "").strip() or default

    def _finlink_accepted_codes(self):
        raw = self._finlink_param("accepted_codes")
        if raw:
            return {code.strip() for code in raw.split(",") if code.strip()}
        return set(FINLINK_ACCEPTED_CODES)


    def _finlink_bank_address(self, bank):
        if not bank:
            return ""
        parts = [
            bank.name,
            bank.street,
            bank.street2,
            self._finlink_pick(bank, "city"),
            self._finlink_pick(bank, "state", "state_id"),
            bank.zip,
            self._finlink_pick(bank, "country", "country_id"),
        ]
        return ", ".join(text for text in (self._finlink_text(p) for p in parts) if text)


    @staticmethod
    def _finlink_pick(record, *names):
        """First of these fields that exists on the record AND has a value."""
        for name in names:
            if name in record._fields and record[name]:
                return record[name]
        return False

    def _finlink_source_details(self):
        """Debit side (the ministry's own account). Read from System
        Parameters so no account number is ever hardcoded."""
        keys = ("source_account", "source_account_name", "source_address")
        values = {key: self._finlink_param(key) for key in keys}
        missing = [PARAM_PREFIX + key for key, value in values.items() if not value]
        if missing:
            raise UserError(_(
                "FinLink debit account is not configured.\n\n"
                "Create these System Parameters (Settings > Technical > System Parameters):\n%s"
            ) % "\n".join(missing))
        return values

    def _finlink_build_items(self,source):
        self.ensure_one()
        items, problems, seen = [], [], set()

        reference = (self.voucher_number or "").strip()
        label = reference or self.display_name or str(self.id)

        bank_account = self.partner_bank_id
        bank = bank_account.bank_id
        beneficiary_name = bank_account.acc_holder_name or bank_account.partner_id.name
        bic = (
            self._finlink_pick(bank_account, "bank_swift_code", "bank_bic")
            or self._finlink_pick(bank, "bic")
        )

        item = {
            "grphdr_msgid": reference,
            "intrbksttlmamt_ccy": self.currency_id.name,
            "intrbksttlmamt": "%.2f" % self.amount,
            "dbtracct_id_othr_id": source["source_account"],
            "dbtr_nm": source["source_account_name"],
            "dbtr_pstladr_adrline": source["source_address"],
            "instdagt_fininstnid_bicfi": bic,
            "cdtracct_id_othr_id": bank_account.acc_number,
            "cdtr_nm": beneficiary_name,
            "pstladr_adrline": self._finlink_bank_address(bank),
            # No purpose field was given - order + voucher is a safe default.
            "rmtinf_ustrd": _("Payment %s - %s") % (self.name, reference),
        }

        missing = [key for key, value in item.items() if not value]
        if not self.amount or self.amount <= 0:
            missing.append("amount > 0")
        if reference and reference in seen:
            missing.append("unique voucher_number")
        seen.add(reference)

        if missing:
            problems.append("%s: %s" % (label, ", ".join(missing)))

        if problems:
            raise UserError(_(
                "Cannot send to FinLink - these payment requests have missing or invalid data:\n\n%s"
            ) % "\n".join(problems))

        return item


    def _send_finlink_single(self):
        self.ensure_one()
        items, problems, seen = [], [], set()

        # ---------------- validation (raises BEFORE anything is written) --------
        if self.state != "approved":
            raise UserError(_("Only approved Payment Request can be sent to FinLink."))

        
        config = self.env["integration.configuration"].search(
            [("code", "=", "finlink"), ("active", "=", True)], limit=1,
        )
        if not config:
            raise UserError(_("No active FinLink integration configuration was found."))

        
        # Add already accepted validation
        

        

        if not self.date:
            raise UserError(_("The Payment Order has no date."))

        source = self._finlink_source_details()
        items = self._finlink_build_items(source)

       

        payload = items
        # ---------------- token + URL ------------------------------------------
        access_token = config.get_access_token()
        url = config.base_url.rstrip("/") + config.single_transaction_path
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Access-token": access_token,
        }

        # Persist references before sending (spec 5.8.1 step 1).
        trace_id = str(uuid.uuid4())
        self.write({
            "finlink_reference": self.voucher_number,
            "finlink_batch_instruction_no": self.voucher_number,
            "finlink_trace_id": trace_id,
        })

        # ---------------- call FinLink (audited) -------------------------------
        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="finlink",
            direction="outbound",
            api_name="Payment Instruction (Single)",
            endpoint=url,
            http_method="POST",
            request_headers=headers,
            request_payload=payload,
            trace_id=trace_id,
            model_name="account.payment",
            record_id=self.id,
            record_reference=self.voucher_number,
        )


        try:
            response = requests.post(
                url, json=payload, headers=headers,
                timeout=config.timeout_seconds or 30,
                verify=config.ssl_verify,
            )
        except requests.exceptions.Timeout as error:
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(error))
            return self._finlink_record_failure(_("Connection timeout while contacting FinLink."))
        except requests.exceptions.ConnectionError as error:
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(error))
            return self._finlink_record_failure(_("Could not connect to FinLink: %s") % error)
        except Exception as error:
            ApiAuditService.complete(audit_log, start_time, 500, error_message=str(error))
            return self._finlink_record_failure(_("FinLink request failed: %s") % error)

        try:
            result = response.json()
        except ValueError:
            result = {"raw_response": response.text or ""}

        if not 200 <= response.status_code < 300:
            message = (result.get("message") if isinstance(result, dict) else None) or response.text \
                or _("FinLink rejected the batch (HTTP %s).") % response.status_code
            ApiAuditService.complete(
                audit_log, start_time, response.status_code,
                response_payload=result, error_message=message,
            )
            return self._finlink_record_failure(message, response.status_code)

        ApiAuditService.complete(audit_log, start_time, response.status_code, response_payload=result)

        # ---------------- per-item outcomes (spec 7.2.2) -----------------------
        by_reference = {}
        for entry in (result.get("data") or []) if isinstance(result, dict) else []:
            if isinstance(entry, dict) and entry.get("grphdr_msgid"):
                by_reference[str(entry["grphdr_msgid"]).strip()] = entry

        accepted_codes = self._finlink_accepted_codes()
        results = self._finlink_item_results_dict()   # keeps earlier accepted items
        first_ok = None
        success = failure = 0

        return "success", _("FinLink batch %s sent: %s item(s) accepted.") % (self.voucher_number, success)




    def action_inquire_finlink_status(self):
        """Query FinLink for the latest status of this payment."""
        self.ensure_one()
        config = self.env["integration.configuration"].search(
            [("code", "=", "finlink"), ("active", "=", True)], limit=1
        )
        if not config:
            raise UserError(_("No active FinLink integration configuration was found."))

        frommember = (
            self.env["ir.config_parameter"].sudo().get_param("tbip_finlink.frommember") or ""
        ).strip()
        if not frommember:
            raise UserError(_(
                "FinLink member code is not configured. Set the System Parameter "
                "'tbip_finlink.frommember'."
            ))

        reference = (
            getattr(self, "voucher_number", False)
            or self.finlink_reference
            or ""
        )
        reference = str(reference).strip()
        if not reference:
            raise UserError(_("No payment reference is available for the FinLink status inquiry."))

        url = config.base_url.rstrip("/") + "/report/transaction"
        payload = {"frommember": frommember, "reference": reference}
        trace_id = str(uuid.uuid4())
        access_token = config.get_access_token()
        headers = {
            "Access-token": access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="finlink",
            direction="outbound",
            api_name="Payment Status Inquiry",
            endpoint=url,
            http_method="POST",
            request_headers=headers,
            request_payload=payload,
            trace_id=trace_id,
            model_name="account.payment",
            record_id=self.id,
            record_reference=reference,
        )

        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=config.timeout_seconds or 30,
                verify=config.ssl_verify,
            )
        except requests.exceptions.Timeout as error:
            message = _("FinLink status inquiry timed out: %s") % error
            _logger.exception("FinLink status inquiry timeout; reference=%s trace_id=%s", reference, trace_id)
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(error))
            self.write({"finlink_status": "Inquiry Failed", "finlink_response_message": message})
            return self._finlink_notification("danger", message, sticky=True)
        except requests.exceptions.RequestException as error:
            message = _("Could not connect to FinLink for status inquiry: %s") % error
            _logger.exception("FinLink status inquiry request failed; reference=%s trace_id=%s", reference, trace_id)
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(error))
            self.write({"finlink_status": "Inquiry Failed", "finlink_response_message": message})
            return self._finlink_notification("danger", message, sticky=True)

        try:
            result = response.json()
        except ValueError:
            result = {"raw_response": response.text or ""}

        if isinstance(result, dict):
            response_message = (
                result.get("message") or result.get("MSG") or result.get("msg")
                or result.get("description") or result.get("status_message")
            )
            response_code = (
                result.get("code") or result.get("CD") or result.get("response_code")
                or result.get("status_code")
            )
            response_status = result.get("status") or result.get("transaction_status") or result.get("state")
        else:
            response_message = None
            response_code = None
            response_status = None

        if not response_message:
            response_message = json.dumps(result, ensure_ascii=False, default=str)

        vals = {"finlink_response_message": str(response_message)}
        if response_code is not None:
            vals["finlink_response_code"] = str(response_code)
        if response_status is not None:
            vals["finlink_status"] = str(response_status)
        elif 200 <= response.status_code < 300:
            vals["finlink_status"] = "Inquiry Completed"
        else:
            vals["finlink_status"] = "Inquiry Failed"
        self.write(vals)

        if 200 <= response.status_code < 300:
            ApiAuditService.complete(
                audit_log, start_time, response.status_code, response_payload=result
            )
            _logger.info(
                "FinLink status inquiry completed; reference=%s http_status=%s trace_id=%s",
                reference, response.status_code, trace_id,
            )
            return self._finlink_notification(
                "success",
                _("FinLink status response for %s: %s") % (reference, response_message),
                sticky=True,
            )

        ApiAuditService.complete(
            audit_log, start_time, response.status_code,
            response_payload=result, error_message=str(response_message),
        )
        _logger.warning(
            "FinLink status inquiry failed; reference=%s http_status=%s message=%s trace_id=%s",
            reference, response.status_code, response_message, trace_id,
        )
        return self._finlink_notification(
            "danger",
            _("FinLink status inquiry failed for %s (HTTP %s): %s")
            % (reference, response.status_code, response_message),
            sticky=True,
        )


    def action_send_to_finlink(self):
        self.ensure_one()
        notification_type, message = self._send_finlink_single()
        return self._finlink_notification(notification_type, message)