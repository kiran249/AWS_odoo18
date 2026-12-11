import json
import logging
import time
import uuid

import requests

from odoo import fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService

_logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# SET THIS ONE: technical name of the One2many field on payment.order
# that holds its payment requests (the lines FinLink must pay).
# ----------------------------------------------------------------------
FINLINK_REQUEST_FIELD = "payment_request_line_ids"

# Technical name of the selection field on payment.order (values: single / batch)
PAYMENT_RELEASE_FIELD = "payment_release_type"
RELEASE_SINGLE = "single"

# Spec 7.2.2: {FINLINK_BASE_URL}/{PAYMENT_INSTRUCTION_RESOURCE} - "path confirmed
# during onboarding". This is the spec's own PLACEHOLDER. Override it without
# touching code via System Parameter  tbip_finlink.payment_instruction_path
FINLINK_PAYMENT_INSTRUCTION_PATH = "/PAYMENT_INSTRUCTION_RESOURCE"

# Item result codes that mean "accepted" (110 = Accepted Settlement In Process).
# Override via System Parameter  tbip_finlink.accepted_codes  (comma separated).
FINLINK_ACCEPTED_CODES = {"110"}

PARAM_PREFIX = "tbip_finlink."
SEVERITY = {"success": 0, "warning": 1, "danger": 2}


class PaymentOrder(models.Model):
    _inherit = "payment.order"

    finlink_reference = fields.Char(string="FinLink Reference", copy=False, readonly=True)
    finlink_status = fields.Char(string="FinLink Status", copy=False, readonly=True)
    finlink_response_code = fields.Char(string="FinLink Response Code", copy=False, readonly=True)
    finlink_response_message = fields.Char(string="FinLink Response Message", copy=False, readonly=True)
    finlink_transaction_date = fields.Datetime(string="FinLink Transaction Date", copy=False, readonly=True)
    finlink_biz_msg_id = fields.Char(string="FinLink Business Message ID", copy=False, readonly=True)
    finlink_batch_instruction_no = fields.Char(string="FinLink Batch Instruction No", copy=False, readonly=True)
    finlink_total_rows = fields.Integer(string="FinLink Batch Total Rows", copy=False, readonly=True)
    finlink_total_row_success = fields.Integer(string="FinLink Batch Successful Rows", copy=False, readonly=True)

    finlink_trace_id = fields.Char(string="FinLink Trace ID", copy=False, readonly=True)
    finlink_item_results = fields.Text(
        string="FinLink Item Results", copy=False, readonly=True,
        help="Per payment request outcome (keyed by voucher_number = grphdr_msgid). "
             "Accepted items are skipped when the button is pressed again, so a "
             "retry only re-sends the failed ones, with the SAME reference.",
    )

    # ==================================================================
    # Small helpers
    # ==================================================================
    def _finlink_param(self, key, default=None):
        value = self.env["ir.config_parameter"].sudo().get_param(PARAM_PREFIX + key)
        return (value or "").strip() or default

    def _finlink_accepted_codes(self):
        raw = self._finlink_param("accepted_codes")
        if raw:
            return {code.strip() for code in raw.split(",") if code.strip()}
        return set(FINLINK_ACCEPTED_CODES)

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

    def _finlink_item_results_dict(self):
        self.ensure_one()
        try:
            data = json.loads(self.finlink_item_results or "{}")
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def _finlink_accepted_refs(self):
        self.ensure_one()
        return {ref for ref, res in self._finlink_item_results_dict().items() if res.get("state") == "success"}

    @staticmethod
    def _finlink_pick(record, *names):
        """First of these fields that exists on the record AND has a value."""
        for name in names:
            if name in record._fields and record[name]:
                return record[name]
        return False

    @staticmethod
    def _finlink_text(value):
        if isinstance(value, models.BaseModel):
            return value.display_name or ""
        return str(value) if value else ""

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

    # ==================================================================
    # Build the items from the payment requests  (Table 10)
    # Used by BOTH batch and single mode.
    # ==================================================================
    def _finlink_build_items(self, pending, source):
        self.ensure_one()
        items, problems, seen = [], [], set()

        for req in pending:
            reference = (req.payment_request_id.voucher_number or "").strip()
            label = reference or req.display_name or str(req.id)

            bank_account = req.payment_request_id.partner_bank_id
            bank = bank_account.bank_id
            beneficiary_name = bank_account.acc_holder_name or bank_account.partner_id.name
            bic = (
                self._finlink_pick(bank_account, "bank_swift_code", "bank_bic")
                or self._finlink_pick(bank, "bic")
            )

            item = {
                "grphdr_msgid": reference,
                "intrbksttlmamt_ccy": req.payment_request_id.currency_id.name,
                "intrbksttlmamt": "%.2f" % req.payment_request_id.amount,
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
            if not req.payment_request_id.amount or req.payment_request_id.amount <= 0:
                missing.append("amount > 0")
            if reference and reference in seen:
                missing.append("unique voucher_number")
            seen.add(reference)

            if missing:
                problems.append("%s: %s" % (label, ", ".join(missing)))
            items.append(item)

        if problems:
            raise UserError(_(
                "Cannot send to FinLink - these payment requests have missing or invalid data:\n\n%s"
            ) % "\n".join(problems))

        return items

    # ==================================================================
    # Shared: write the order-level outcome from the per-item results
    # ==================================================================
    def _finlink_apply_outcome(self, results, total_rows, first_ok=None):
        self.ensure_one()
        total_accepted = sum(1 for res in results.values() if res.get("state") == "success")

        vals = {
            "finlink_item_results": json.dumps(results, indent=2, ensure_ascii=False, default=str),
            "finlink_total_row_success": total_accepted,
        }
        if total_accepted == total_rows:
            vals.update({
                "finlink_status": (first_ok or {}).get("message") or "Accepted",
                "finlink_response_code": str((first_ok or {}).get("code") or ""),
                "finlink_response_message": (first_ok or {}).get("message"),
            })
        elif total_accepted:
            vals.update({
                "finlink_status": "Partially accepted (%s/%s)" % (total_accepted, total_rows),
                "finlink_response_code": False,
                "finlink_response_message": _("%s item(s) failed - press Send to FinLink again to retry them.") % (total_rows - total_accepted),
            })
        else:
            vals.update({"finlink_status": "Failed", "finlink_response_code": False,
                         "finlink_response_message": _("No item was accepted by FinLink.")})

        if first_ok and first_ok.get("transaction_date"):
            try:
                vals["finlink_transaction_date"] = fields.Datetime.to_datetime(first_ok["transaction_date"])
            except (ValueError, TypeError):
                pass
        self.write(vals)
        return total_accepted

    # ==================================================================
    # Dispatcher: single or batch, decided by payment_release_field
    # ==================================================================
    def _send_finlink(self):
        self.ensure_one()
        if self[PAYMENT_RELEASE_FIELD] == RELEASE_SINGLE:
            return self._send_finlink_single()
        return self._send_finlink_batch()

    # ==================================================================
    # BATCH: one FinLink call for the whole payment order (unchanged logic)
    # Returns (notification_type, message). Business/transport failures are
    # RECORDED and returned - they do not raise, so the failure status
    # survives (a raised UserError would roll the write back).
    # ==================================================================
    def _send_finlink_batch(self):
        self.ensure_one()

        # ---------------- validation (raises BEFORE anything is written) --------
        if self.state != "approved":
            raise UserError(_("Only approved Payment Orders can be sent to FinLink."))

        config = self.env["integration.configuration"].search(
            [("code", "=", "finlink"), ("active", "=", True)], limit=1,
        )
        if not config:
            raise UserError(_("No active FinLink integration configuration was found."))

        all_requests = self[FINLINK_REQUEST_FIELD]
        if not all_requests:
            raise UserError(_("This Payment Order has no payment requests to send."))

        accepted_refs = self._finlink_accepted_refs()
        pending = all_requests.filtered(lambda r: (r.voucher_number or "").strip() not in accepted_refs)
        if not pending:
            raise UserError(_("All payment requests of this order were already accepted by FinLink."))

        currencies = pending.mapped("currency_id")
        if len(currencies) != 1:
            raise UserError(_("All payment requests in a FinLink batch must use the same (single) currency."))

        if not self.date:
            raise UserError(_("The Payment Order has no date."))

        source = self._finlink_source_details()
        items = self._finlink_build_items(pending, source)

        batch_total = round(sum(pending.mapped("amount")), 2)
        if len(pending) == len(all_requests) and float_compare(batch_total, self.total_amount, precision_digits=2) != 0:
            raise UserError(_(
                "The order total (%s) differs from the sum of its payment requests (%s). "
                "Fix the order before sending to FinLink."
            ) % (self.total_amount, batch_total))

        payload = {
            "transaction_type": "PaymentInstruction",
            "instruct_no": self.name,
            "date": self.date.strftime("%Y-%m-%d"),
            "total_amount": "%.2f" % batch_total,
            "total_row": str(len(items)),
            "data": items,
        }

        # ---------------- token + URL ------------------------------------------
        access_token = config.get_access_token()
        url = config.base_url.rstrip("/") + config.batch_transaction_path
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Access-token": access_token,
        }

        # Persist references before sending (spec 5.8.1 step 1).
        trace_id = str(uuid.uuid4())
        self.write({
            "finlink_reference": self.name,
            "finlink_batch_instruction_no": self.name,
            "finlink_total_rows": len(all_requests),
            "finlink_trace_id": trace_id,
        })

        # ---------------- call FinLink (audited) -------------------------------
        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="finlink",
            direction="outbound",
            api_name="Payment Instruction (Batch)",
            endpoint=url,
            http_method="POST",
            request_headers=headers,
            request_payload=payload,
            trace_id=trace_id,
            model_name="payment.order",
            record_id=self.id,
            record_reference=self.name,
        )

        _logger.info("Sending Payment Order %s to FinLink as batch (%s items).", self.name, len(items))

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

        for req in pending:
            reference = (req.voucher_number or "").strip()
            entry = by_reference.get(reference)

            if not entry:
                results[reference] = {
                    "state": "failed", "code": None,
                    "message": "No item-level response received from FinLink.",
                }
                failure += 1
                continue

            code = str(entry.get("code") or "")
            ok = code in accepted_codes
            results[reference] = {
                "state": "success" if ok else "failed",
                "code": code,
                "message": entry.get("message"),
                "biz_msg_idr": entry.get("biz_msg_idr"),
                "transaction_date": entry.get("transaction_date"),
            }
            if ok:
                success += 1
                first_ok = first_ok or entry
            else:
                failure += 1

        self._finlink_apply_outcome(results, len(all_requests), first_ok)

        if failure:
            return "warning", _(
                "FinLink batch %s: %s accepted, %s failed.\nPress the button again to retry the failed items "
                "(same references are reused)."
            ) % (self.name, success, failure)
        return "success", _("FinLink batch %s sent: %s item(s) accepted.") % (self.name, success)

    # ==================================================================
    # SINGLE: one FinLink call PER payment request of the order
    # (this is the logic that used to live in account.payment)
    # ==================================================================
    def _send_finlink_single(self):
        self.ensure_one()

        # ---------------- validation (raises BEFORE anything is sent) ----------
        if self.state != "approved":
            raise UserError(_("Only approved Payment Orders can be sent to FinLink."))

        config = self.env["integration.configuration"].search(
            [("code", "=", "finlink"), ("active", "=", True)], limit=1,
        )
        if not config:
            raise UserError(_("No active FinLink integration configuration was found."))

        all_requests = self[FINLINK_REQUEST_FIELD]
        if not all_requests:
            raise UserError(_("This Payment Order has no payment requests to send."))

        # Already accepted requests are skipped, so a retry only re-sends failed ones.
        accepted_refs = self._finlink_accepted_refs()
        pending = all_requests.filtered(lambda r: (r.voucher_number or "").strip() not in accepted_refs)
        if not pending:
            raise UserError(_("All payment requests of this order were already accepted by FinLink."))

        source = self._finlink_source_details()
        # Validates EVERY pending request first: if one is invalid nothing is sent.
        items = self._finlink_build_items(pending, source)

        access_token = config.get_access_token()
        url = config.base_url.rstrip("/") + config.single_transaction_path

        self.write({
            "finlink_reference": self.name,
            "finlink_total_rows": len(all_requests),
        })

        _logger.info(
            "Sending Payment Order %s to FinLink as single transactions (%s items).",
            self.name, len(items),
        )

        # ---------------- send one by one -------------------------------------
        results = self._finlink_item_results_dict()   # keeps earlier accepted items
        first_ok = None
        last_trace = None
        success = failure = 0
        stop_reason = None

        for req, item in zip(pending, items):
            reference = item["grphdr_msgid"]

            # After a connection problem we stop calling FinLink (avoids N timeouts).
            if stop_reason:
                results[reference] = {"state": "failed", "code": None, "message": stop_reason}
                failure += 1
                continue

            outcome, fatal = self._finlink_send_one(config, url, access_token, item)
            results[reference] = outcome
            last_trace = outcome.get("trace_id") or last_trace
            self._finlink_write_request_status(req, outcome, reference)

            if outcome["state"] == "success":
                success += 1
                first_ok = first_ok or outcome
            else:
                failure += 1

            if fatal:
                stop_reason = _("Not sent - connection problem with FinLink: %s") % outcome.get("message")

        if last_trace:
            self.write({"finlink_trace_id": last_trace})
        self._finlink_apply_outcome(results, len(all_requests), first_ok)

        if failure:
            return "warning", _(
                "FinLink order %s (single): %s accepted, %s failed.\nPress the button again to retry the failed items "
                "(same references are reused)."
            ) % (self.name, success, failure)
        return "success", _("FinLink order %s (single): %s payment(s) accepted.") % (self.name, success)

    def _finlink_send_one(self, config, url, access_token, item):
        """POST ONE payment request. Never raises.
        Returns (outcome_dict, fatal) - fatal=True means a connection-level
        problem (timeout / cannot connect), so the caller stops sending."""
        reference = item["grphdr_msgid"]
        trace_id = str(uuid.uuid4())
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Access-token": access_token,
        }

        start_time = time.perf_counter()
        audit_log = ApiAuditService.start(
            self.env,
            integration="finlink",
            direction="outbound",
            api_name="Payment Instruction (Single)",
            endpoint=url,
            http_method="POST",
            request_headers=headers,
            request_payload=item,
            trace_id=trace_id,
            model_name="payment.order",
            record_id=self.id,
            record_reference=reference,
        )

        def failed(message, code=None):
            return {"state": "failed", "code": code, "message": message, "trace_id": trace_id}

        try:
            response = requests.post(
                url, json=item, headers=headers,
                timeout=config.timeout_seconds or 30,
                verify=config.ssl_verify,
            )
        except requests.exceptions.Timeout as error:
            ApiAuditService.complete(audit_log, start_time, 504, error_message=str(error))
            return failed(_("Connection timeout while contacting FinLink.")), True
        except requests.exceptions.ConnectionError as error:
            ApiAuditService.complete(audit_log, start_time, 503, error_message=str(error))
            return failed(_("Could not connect to FinLink: %s") % error), True
        except Exception as error:
            ApiAuditService.complete(audit_log, start_time, 500, error_message=str(error))
            return failed(_("FinLink request failed: %s") % error), False

        try:
            result = response.json()
        except ValueError:
            result = {"raw_response": response.text or ""}

        if not 200 <= response.status_code < 300:
            message = (result.get("message") if isinstance(result, dict) else None) or response.text \
                or _("FinLink rejected the payment (HTTP %s).") % response.status_code
            ApiAuditService.complete(
                audit_log, start_time, response.status_code,
                response_payload=result, error_message=message,
            )
            return failed(message, str(response.status_code)), False

        ApiAuditService.complete(audit_log, start_time, response.status_code, response_payload=result)

        entry = self._finlink_single_entry(result, reference)
        code = str(entry.get("code") or "")
        ok = code in self._finlink_accepted_codes()
        message = entry.get("message")
        if not code and not message:
            message = _("No result code received from FinLink.")

        return {
            "state": "success" if ok else "failed",
            "code": code,
            "message": message,
            "biz_msg_idr": entry.get("biz_msg_idr"),
            "transaction_date": entry.get("transaction_date"),
            "trace_id": trace_id,
        }, False

    @staticmethod
    def _finlink_single_entry(result, reference):
        """Find the result entry in the single-transaction response.
        Handles: top-level code/message, data = {...}, or data = [ {...} ]."""
        if not isinstance(result, dict):
            return {}
        data = result.get("data")
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and str(entry.get("grphdr_msgid") or "").strip() == reference:
                    return entry
            if len(data) == 1 and isinstance(data[0], dict):
                return data[0]
        elif isinstance(data, dict):
            return data
        return result

    def _finlink_write_request_status(self, req, outcome, reference):
        """Copy the outcome to the payment request, so the line shows its own
        message. Only writes fields that really exist on that model."""
        payment = req.payment_request_id
        if not payment:
            return
        ok = outcome.get("state") == "success"
        vals = {
            "finlink_reference": reference,
            "finlink_trace_id": outcome.get("trace_id"),
            "finlink_status": "Accepted" if ok else "Failed",
            "finlink_response_code": outcome.get("code") or False,
            "finlink_response_message": str(outcome.get("message") or ""),
            "finlink_transaction_date": str(outcome.get("transaction_date") or "") or False,
        }
        payment.write({key: value for key, value in vals.items() if key in payment._fields})

    def _finlink_record_failure(self, message, http_status=None):
        self.write({
            "finlink_status": "Failed",
            "finlink_response_code": str(http_status) if http_status else False,
            "finlink_response_message": message,
        })
        return "danger", _(
            "FinLink batch %s was NOT accepted.\n%s\n\nPress the button again to retry - the same references are reused."
        ) % (self.name, message)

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

    # ==================================================================
    # Buttons
    # ==================================================================

    def action_inquire_finlink_status(self):
        """Query FinLink for the latest status of this payment order."""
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

        reference = str(self.finlink_reference or "").strip()
        if not reference:
            raise UserError(_("No payment order reference is available for the FinLink status inquiry."))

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
            model_name="payment.order",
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
        """Form button: send THIS order (single or batch, by payment_release_type)."""
        self.ensure_one()
        notification_type, message = self._send_finlink()
        return self._finlink_notification(notification_type, message)

    def action_send_batch_to_finlink(self):
        """List button (several orders selected): each order is sent by its own release type."""
        lines, worst = [], "success"
        for order in self:
            try:
                notification_type, message = order._send_finlink()
            except UserError as error:      # validation only - nothing was written
                notification_type, message = "danger", str(error)
            lines.append("%s: %s" % (order.name, message))
            if SEVERITY[notification_type] > SEVERITY[worst]:
                worst = notification_type
        return self._finlink_notification(worst, "\n\n".join(lines), sticky=True)


class PaymentOrderline(models.Model):
    _inherit = "payment.order.line"

    finlink_response_message = fields.Char(string="Message", related="payment_request_id.finlink_response_message")