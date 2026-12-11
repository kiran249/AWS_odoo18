import uuid

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError,UserError

from lxml import etree

from odoo.fields import Command



import json
import logging
import requests


_logger = logging.getLogger(__name__)


def _to_float(value):
    """Safely convert an optional TaxRIS numeric value to float."""
    try:
        return float(value) if value not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


from datetime import date, datetime

class RevenueReceipt(models.Model):
    _inherit = "revenue.receipt"


    transaction_type = fields.Selection(
        [("receipt", "Receipt"), ("refund", "Refund")],
        string="Transaction Type",
        default="receipt",
    )
    revenue_type = fields.Selection([('taxris','Taxris'),('asycuda','Asycuda')])
    revenue_receipt_id =  fields.Many2one('revenue.receipt',string="Receipt")

    receipt_id = fields.Char(string="Receipt ID")
    tax_deposit_type = fields.Char(string="Tax Depost Type",tracking=True,)
    bank_transaction_id = fields.Char(string="Bank Transaction ID")
    idempotency_key = fields.Char(string="Idempotency Key")
    payment_method = fields.Char(string="Method of Payment",tracking=True,)
    revenue_code = fields.Char(string="Revenue Code")
    coa_code = fields.Char(string="COA Code")
    bank_code = fields.Char(string="Bank Code")
    bank_branch = fields.Char(string="Bank Branch")
    bank_account_number = fields.Char(string="Bank Account Number")
    tax_period = fields.Char(string="Tax Period")
    source_system = fields.Char(string="Source System")
    currency = fields.Char(string="Currency")
    payment_timestamp = fields.Datetime(string="Payment Timestamp")
    submission_timestamp = fields.Datetime(string="Submission Timestamp")

    partner_id = fields.Many2one(
        "res.partner",
        string="Payer",
        required=False,
        tracking=True,
    )

    taxris_rect_org = fields.Char(
        string="Collection Agency/Channel Code (RECT_ORG)",
        default=False,
        help="Sent to TaxRIS as RECT_ORG on collection confirmation. "
             "MUST be the real 2-character agency code TaxRIS has "
             "confirmed - per the Outbound API Consumption Guide "
             "Section 5.1, placeholder labels like 'IFMIS' or 'CASH' "
             "must NOT be used unless TaxRIS explicitly confirms them "
             "as valid codes.",
    )

    # ---------------------------------------------------------
    # TAXRIS INTEGRATION STATUS
    # ---------------------------------------------------------

    taxris_status = fields.Selection(
        [
            ("not_sent", "Not Sent"),
            ("pending", "Pending"),
            ("recorded", "Recorded in TaxRIS"),
            ("rejected", "Rejected by TaxRIS"),
            ("error", "Integration Error"),
        ],string="TaxRIS Status",default="not_sent",copy=False,tracking=True,)

    taxris_try_receipt_no = fields.Char(string="TaxRIS TRY Receipt No.",copy=False,readonly=True,)

    taxris_request_payload = fields.Text(string="TaxRIS Request",copy=False,readonly=True,)

    taxris_response_payload = fields.Text(string="TaxRIS Response",copy=False,readonly=True,)

    taxris_result_code = fields.Char(string="TaxRIS Result Code",copy=False,readonly=True,)

    taxris_result_message = fields.Text(string="TaxRIS Result Message",copy=False,readonly=True,)

    taxris_trace_id = fields.Char(string="TaxRIS Trace ID",copy=False,readonly=True,)

    taxris_submission_date = fields.Datetime(string="TaxRIS Submission Date",copy=False,readonly=True,)

    taxris_attempt_count = fields.Integer(string="TaxRIS Attempt Count",default=0,copy=False,readonly=True,)


    #-- Mode B --

    # Work Result
    taxris_bill_result_cd = fields.Char(string="Result Code (CD)", readonly=True, copy=False)
    taxris_bill_result_msg = fields.Char(string="Result Message (MSG)", readonly=True, copy=False)
    taxris_bill_result_cnt = fields.Integer(string="Result Count (CNT)", readonly=True, copy=False)


    # TaxBill
    taxris_bill_barcode = fields.Char(string="Bill Barcode (BARCD)")
    taxris_bill_tin = fields.Char(string="Bill TIN")
    taxris_bill_inquired = fields.Boolean(default=False, copy=False, readonly=True)
    bill_inquiry_raw = fields.Text(readonly=True, copy=False)
    taxris_bill_taxpayer_name = fields.Char(readonly=True, copy=False)
    taxris_bill_org_cd = fields.Char(string="Jurisdiction Code (ORG_CD)", readonly=True, copy=False)
    taxris_bill_conf_dd = fields.Char(string="Issued Date (CONF_DD)", readonly=True, copy=False)
    taxris_bill_payable_currency = fields.Char(string="Currency Code (CUR_CD)", readonly=True, copy=False)
    taxris_bill_cur_pay_amt = fields.Float(string="Total Currency Amount (CUR_PAY_AMT)", readonly=True, copy=False)
    taxris_bill_cur_ex_rate = fields.Char(string="Currency Exchange Rate (CUR_EX_RATE)", readonly=True, copy=False)
    taxris_bill_payable_amount = fields.Float(string="Total Tax Amount (PAY_AMT)", readonly=True, copy=False)
    taxris_bill_try_rect_dd = fields.Char(string="Receive Date (TRY_RECT_DD)", readonly=True, copy=False)
    taxris_bill_try_rect_no = fields.Char(string="TaxRIS Receipt No. (TRY_RECT_NO)", readonly=True, copy=False)
    taxris_bill_try_receipt_no = fields.Char(
        string="TaxRIS Bill TRY Receipt No. (TRY_RECT_NO)",
        readonly=True,
        copy=False,
        help="TRY receipt number returned by TaxRIS during bill inquiry or collection confirmation.",
    )

    # ================================================================
    # SHARED RESPONSE MAPPER - used by Bill Inquiry (via the wizard) and
    # by Collection Confirmation, since both return the same
    # Result + TaxBill shape (Outbound Consumption Guide 4.4/4.5, 5.2/8.8.2).
    #
    # Accepts TaxBill as a single object OR a list. The Bill Inquiry
    # wizard now passes exactly ONE chosen bill here. If a list with
    # several bills ever reaches this method, only the FIRST is mapped
    # onto the structured fields; the full response stays in
    # bill_inquiry_raw so nothing is lost.
    # ================================================================

    @staticmethod
    def _parse_taxris_date(value):
        """Convert TaxRIS date strings (YYYYMMDD or YYYY-MM-DD) to an Odoo date."""
        if not value:
            return False

        value = str(value).strip()
        for date_format in ("%Y%m%d", "%Y-%m-%d", "%Y/%m/%d"):
            try:
                return fields.Date.to_string(
                    datetime.strptime(value, date_format).date()
                )
            except ValueError:
                continue

        _logger.warning("Unrecognized TaxRIS date format: %r", value)
        return False

    def _get_or_create_taxpayer_partner(self, tin, taxpayer_name):
        """Find the taxpayer by TIN; create a partner only when a name is available."""
        self.ensure_one()

        Partner = self.env["res.partner"]
        tin_value = (tin or "").strip()
        tin_digits = "".join(character for character in tin_value if character.isdigit())
        name = (taxpayer_name or "").strip()

        partner = False
        if tin_value:
            partner = Partner.search([("vat", "=", tin_value)], limit=1)

        if not partner and tin_digits and tin_digits != tin_value:
            partner = Partner.search([("vat", "=", tin_digits)], limit=1)

        if not partner and name:
            # Exact name match is a fallback only; TIN remains the preferred key.
            partner = Partner.search([("name", "=", name)], limit=1)

        if not partner and name:
            partner_vals = {"name": name,
                            "company_type":'company',
                            "is_revenue_payer":True}
            if tin_value:
                partner_vals["vat"] = tin_value
            partner = Partner.create(partner_vals)

        return partner

    def _apply_taxris_bill_response(self, data):
        """Map the selected TaxRIS bill into both TaxRIS-specific and receipt fields.

        TaxBill may be a dictionary or a list. The wizard should pass one selected
        bill; if multiple bills are passed, the first is mapped and the full
        response is preserved in bill_inquiry_raw.
        """
        self.ensure_one()

        data = data or {}
        result = data.get("Result") or data.get("WorkResult") or {}
        raw_tax_bill = data.get("TaxBill") or {}

        if isinstance(raw_tax_bill, list):
            bills = [bill for bill in raw_tax_bill if isinstance(bill, dict)]
        else:
            bills = [raw_tax_bill] if isinstance(raw_tax_bill, dict) and raw_tax_bill else []

        if len(bills) > 1:
            _logger.warning(
                "TaxRIS returned %s bills for receipt %s. Only the first bill's "
                "details are mapped; the full response is preserved in bill_inquiry_raw.",
                len(bills), self.display_name,
            )

        bill = bills[0] if bills else {}
        tin = bill.get("TIN")
        taxpayer_name = bill.get("TAXR_FUL_NM")
        barcode = bill.get("BARCD")
        payable_amount = bill.get("PAY_AMT")
        try_receipt_no = bill.get("TRY_RECT_NO")
        try_receipt_date = bill.get("TRY_RECT_DD")

        vals = {
            "bill_inquiry_raw": json.dumps(data, indent=4, default=str, ensure_ascii=False),
            "taxris_bill_result_cd": result.get("CD"),
            "taxris_bill_result_msg": result.get("MSG"),
            "taxris_bill_result_cnt": result.get("CNT") or len(bills) or 0,

            # TaxRIS-specific fields.
            "taxris_bill_barcode": barcode,
            "taxris_bill_tin": tin,
            "taxris_bill_taxpayer_name": taxpayer_name,
            "taxris_bill_org_cd": bill.get("ORG_CD"),
            "taxris_bill_conf_dd": bill.get("CONF_DD"),
            "taxris_bill_payable_currency": bill.get("CUR_CD"),
            "taxris_bill_cur_pay_amt": _to_float(bill.get("CUR_PAY_AMT")),
            "taxris_bill_cur_ex_rate": str(bill.get("CUR_EX_RATE") or "") or False,
            "taxris_bill_payable_amount": _to_float(payable_amount),
            "taxris_bill_try_rect_dd": try_receipt_date,
            "taxris_bill_try_rect_no": try_receipt_no,
            "taxris_bill_try_receipt_no": try_receipt_no,

            # Standard revenue.receipt fields.
            "tin": tin or False,
        }

        # partner_id is a Many2one, so it must contain a res.partner ID,
        # not the taxpayer-name string from the API.
        partner = self._get_or_create_taxpayer_partner(tin, taxpayer_name)
        if partner:
            vals["partner_id"] = partner.id

        # PAY_AMT is the TaxRIS payable amount used for collection confirmation.
        # Do not replace a valid amount with zero if the response omits PAY_AMT.
        if payable_amount not in (None, ""):
            pay_amount = _to_float(payable_amount)
            if len(self.line_ids) == 1:
                self.line_ids.amount = pay_amount          # keep the user's account
            elif not self.line_ids:
                _logger.info("Receipt %s has no lines; add a revenue line for %s.",
                            self.display_name, pay_amount)
            # several lines: leave as is, checked at submission (below)
        #if payable_amount not in (None, ""):
        #    vals["amount"] = _to_float(payable_amount)

        # TRY_RECT_DD is the TaxRIS receipt date. It can be absent before payment
        # has been confirmed, so only overwrite the standard date when supplied
        # in a recognized format. CONF_DD is the bill-issued date, not TRY_RECT_DD.
        parsed_receipt_date = self._parse_taxris_date(try_receipt_date)
        if parsed_receipt_date:
            vals["date"] = parsed_receipt_date

        # Preserve the existing barcode/receipt identifier if the response has
        # no BARCD; otherwise populate it from the bill.
        if barcode:
            vals["receipt_id"] = barcode

        vals["taxris_bill_inquired"] = True
        self.write(vals)

    def action_inquire_taxris_bill(self):
        """Opens the Bill Inquiry wizard for THIS receipt: choose Barcode or
        TIN, see every bill TaxRIS returns, tick the one to use. (A TIN can
        return several bills, which a single form field cannot hold.)"""
        self.ensure_one()

        context = {"default_receipt_id": self.id}
        if self.taxris_bill_barcode:
            context.update({"default_inquiry_type": "barcode", "default_barcode": self.taxris_bill_barcode})
        elif self.tin:
            context.update({"default_inquiry_type": "tin", "default_tin": self.tin})

        return {
            "type": "ir.actions.act_window",
            "name": _("Inquire TaxRIS Bill"),
            "res_model": "taxris.bill.inquiry.wizard",
            "view_mode": "form",
            "target": "new",
            "context": context,
        }


    def action_collection_confirmation(self):

        for record in self:

            if not record._is_taxris_submission_required():
                continue

            try:
                result = record.action_send_to_taxris()

                # ----------------------------------------------------
                # TaxRIS business rejection.
                # Example:
                # CD = 201
                # MSG = The barcode does not exist.
                # ----------------------------------------------------
                if result is False and record.taxris_status == "rejected":
                    raise UserError(
                        _(
                            "TaxRIS Collection Confirmation Failed.\n\n"
                            "Result Code: %s\n"
                            "Message: %s"
                        )% (record.taxris_result_code or "",record.taxris_result_message or "",))

            except UserError as error:
                _logger.warning("TaxRIS Collection Confirmation failed for receipt %s: %s",record.name,error,)

                # Do not overwrite a business rejection.
                if record.taxris_status != "rejected":
                    record.write({
                        "taxris_status": "error",
                        "taxris_result_message": str(error),
                    })

                # Show popup to the user.
                raise

    # ================================================================
    # DETERMINE WHETHER THIS RECORD SHOULD GO TO TAXRIS
    # ================================================================

    def _is_taxris_submission_required(self):
        self.ensure_one()

        if self.source_type == "tax_system":
            return False

        if self.transaction_type == "refund":
            return False

        return True

    # ================================================================
    # GENERATE TRY RECEIPT NUMBER
    # ================================================================

    def _get_taxris_try_receipt_no(self):
        self.ensure_one()

        if self.taxris_bill_try_rect_no and self.taxris_bill_try_rect_no != 'NA':
            return self.taxris_bill_try_rect_no

        sequence = self.env["ir.sequence"].next_by_code("taxris.try.receipt")

        if not sequence:
            raise UserError(
                _(
                    "TaxRIS TRY Receipt Number sequence is not configured.\n\n"
                    "Please create an ir.sequence with code:\n"
                    "taxris.try.receipt"
                )
            )

        self.taxris_bill_try_rect_no = sequence

        return sequence

    # ================================================================
    # PAYMENT METHOD
    # ================================================================

    def _get_taxris_payment_method(self):
        self.ensure_one()

        return (self.payment_method or self.payment_mode_id.payment_category)


    # ================================================================
    # VALIDATE TAXRIS DATA
    # ================================================================

    def _validate_taxris_submission(self):
        self.ensure_one()

        if self.transaction_type != "refund" and not self.taxris_bill_inquired:
            raise UserError(_("Cannot submit receipt %s to TaxRIS.\n\n""Run 'Inquire TaxRIS Bill' first (Step F1/F2) before ""confirming the collection.")% self.name)

        barcode = (self.receipt_id or self.taxris_bill_barcode)

        if not barcode:
            raise UserError(_("Cannot submit receipt %s to TaxRIS.\n\n""Barcode is required.")% self.name)

        if not self.taxris_rect_org:
            raise UserError(_("Cannot submit receipt %s to TaxRIS.\n\n""RECT_ORG is required.")% self.name)

        if not self.date:
            raise UserError(_("Cannot submit receipt %s to TaxRIS.\n\n""Receipt Date is required.")% self.name)

        if not self._get_taxris_payment_method():
            raise UserError(_("Cannot submit receipt %s to TaxRIS.\n\n""Payment Method (PAY_MTD) is required.")% self.name)

        if not self.amount or self.amount <= 0:
            raise UserError(_("Cannot submit receipt %s to TaxRIS.\n\n""Payment Amount (PAY_AMT) must be greater than zero.")% self.name)

        # NEW: total of the revenue lines must match the TaxRIS bill amount
        if (self.taxris_bill_payable_amount and self.currency_id.compare_amounts(
                    self.amount, self.taxris_bill_payable_amount) != 0):
            raise UserError(
                _("Cannot submit receipt %s to TaxRIS.\n\nTotal of revenue lines (%s) ""does not match the TaxRIS bill amount (%s).")% (self.name, self.amount, self.taxris_bill_payable_amount))

    # ================================================================
    # SEND TO TAXRIS
    # ================================================================

    def action_send_to_taxris(self):
        """
        Submit the approved receipt to TaxRIS.
        """

        self.ensure_one()

        # ------------------------------------------------------------
        # Only approved receipts can be sent.
        # ------------------------------------------------------------

        if self.state != "approved":
            raise UserError(_("Only approved receipts can be submitted to TaxRIS."))

        # ------------------------------------------------------------
        # Do not send records that are not meant for TaxRIS.
        # ------------------------------------------------------------

        if not self._is_taxris_submission_required():
            _logger.info("Receipt %s does not require TaxRIS submission.",self.name,)
            return True

        # ------------------------------------------------------------
        # Do not submit a receipt that was already successfully recorded.
        # ------------------------------------------------------------

        if self.taxris_status == "recorded":
            _logger.info("Receipt %s is already recorded in TaxRIS.",self.name,)
            return True

        # ------------------------------------------------------------
        # Generate trace ID.
        # ------------------------------------------------------------

        trace_id = self.taxris_trace_id or str(uuid.uuid4())

        self.write(
            {
                "taxris_status": "pending",
                "taxris_trace_id": trace_id,
                "taxris_submission_date": fields.Datetime.now(),
                "taxris_attempt_count": (self.taxris_attempt_count + 1),
            }
        )

        try:

            # --------------------------------------------------------
            # Validate data before calling TaxRIS.
            # --------------------------------------------------------

            self._validate_taxris_submission()

            # --------------------------------------------------------
            # Generate TRY receipt number.
            # --------------------------------------------------------

            self._get_taxris_try_receipt_no()

            # --------------------------------------------------------
            # Import service.
            # --------------------------------------------------------

            from ..services.taxris_service import TaxRISService

            service = TaxRISService(self.env)

            # --------------------------------------------------------
            # Submit.
            # --------------------------------------------------------

            result = service.submit_payment(self)

            # --------------------------------------------------------
            # Save request.
            # --------------------------------------------------------

            configuration = service._get_configuration()
            request_payload = service._prepare_payment_payload(self, configuration)

            vals = {
                "taxris_request_payload": json.dumps(request_payload,indent=4,default=str,),
                "taxris_response_payload": json.dumps(result.get("response", {}),indent=4,default=str,),
                "taxris_result_code": result.get("result_code"),
                "taxris_result_message": result.get("result_message"),
            }

            # --------------------------------------------------------
            # SUCCESS
            # --------------------------------------------------------

            if result.get("success"):

                vals["taxris_status"] = "recorded"

                self.write(vals)

                # Collection Confirmation returns the same Result +
                # TaxBill shape as Bill Inquiry (Section 8.8.2) - map it
                # onto the same structured fields so the record reflects
                # TaxRIS's FINAL confirmed bill details (TRY_RECT_NO /
                # TRY_RECT_DD are only populated once payment is confirmed).
                self._apply_taxris_bill_response(result.get("response", {}))

                _logger.info(
                    "Receipt %s successfully submitted to TaxRIS.",
                    self.name,
                )

                return True

            # --------------------------------------------------------
            # TAXRIS BUSINESS REJECTION
            # --------------------------------------------------------

            vals["taxris_status"] = "rejected"

            self.write(vals)

            _logger.warning(
                "TaxRIS rejected receipt %s: %s",
                self.name,
                result.get("result_message"),
            )

            return False

        except UserError as error:

            _logger.exception(
                "TaxRIS submission failed for receipt %s",
                self.name,
            )

            self.write(
                {
                    "taxris_status": "error",
                    "taxris_result_message": str(error),
                }
            )

            raise

        except Exception as error:

            _logger.exception(
                "Unexpected TaxRIS error for receipt %s",
                self.name,
            )

            self.write(
                {
                    "taxris_status": "error",
                    "taxris_result_message": str(error),
                }
            )

            raise UserError(
                _(
                    "TaxRIS submission failed for receipt %s.\n\n%s"
                )
                % (self.name, error)
            )
        
    


    # ======================================================================
    # tbip_taxris_integration  ->  your TaxRIS revenue_receipt.py
    #
    # 1) Change the import line at the top of the file from
    #        from odoo.exceptions import UserError
    #    to
    #        from odoo.exceptions import UserError, ValidationError
    #
    # 2) Paste the two methods below INSIDE class RevenueReceipt
    #    (the class that has transaction_type / action_send_to_taxris).
    # ======================================================================

    # ================================================================
    # JOURNAL ENTRY: normal receipt -> original logic, refund -> reversal
    # ================================================================

    def _create_journal_entry(self):
        refunds = self.filtered(lambda r: r.transaction_type == "refund")
        normal = self - refunds

        # Normal receipts: untouched, handled by tbip_revenue_recording.
        if normal:
            super(RevenueReceipt, normal)._create_journal_entry()

        # Refunds: reversed entry.
        if refunds:
            refunds._create_refund_journal_entry()

        return True

    def _create_refund_journal_entry(self):
        """Refund = reversal of a receipt:
            Dr Revenue account
            Cr Bank (journal default account)
        The amount on the record stays positive."""
        for record in self:
            if record.move_id:
                continue

            # ---- the original receipt must be booked before it can be refunded ----
            original = record.revenue_receipt_id
            if original:
                if original.transaction_type == "refund":
                    raise ValidationError(
                        _("Refund %s is linked to %s, which is itself a refund. "
                        "A refund must be linked to the original receipt.")
                        % (record.name, original.name)
                    )
                if original.state != "approved" or not original.move_id:
                    raise ValidationError(
                        _("Refund %s cannot be approved: the original receipt %s "
                        "is not approved and posted yet.")
                        % (record.name, original.name)
                    )
                # Total of all refunds on this receipt must not exceed its amount
                other_refunds = self.search([
                    ("revenue_receipt_id", "=", original.id),
                    ("transaction_type", "=", "refund"),
                    ("state", "=", "approved"),
                    ("id", "!=", record.id),
                ])
                total_refunded = sum(other_refunds.mapped("amount")) + record.amount
                if original.currency_id.compare_amounts(total_refunded, original.amount) > 0:
                    raise ValidationError(
                        _("Refund %s cannot be approved: total refunds (%s) would be "
                        "more than the original receipt %s amount (%s).")
                        % (record.name, total_refunded, original.name, original.amount)
                    )

            if not record.journal_id:
                raise ValidationError(_("Please select a Journal."))

            move = self.env["account.move"].create(
                record._prepare_move_vals(
                    record.journal_id, record.date, record.name, reverse=True
                )
            )
            move.action_post()
            record.move_id = move.id




    def _prepare_refund_lines(self, refund_amount):
        """Split refund_amount across this receipt's lines in proportion to
        each line's amount. The last line takes the rounding remainder, so
        the lines always add up to refund_amount exactly."""
        self.ensure_one()
        currency = self.currency_id
        lines = self.line_ids
        total = sum(lines.mapped("amount"))
        commands, allocated = [], 0.0

        for index, line in enumerate(lines):
            if index == len(lines) - 1:
                share = currency.round(refund_amount - allocated)
            else:
                share = currency.round(refund_amount * line.amount / total)
                allocated += share
            if currency.compare_amounts(share, 0.0) > 0:
                commands.append(Command.create({
                    "revenue_account_id": line.revenue_account_id.id,
                    "description": line.description,
                    "amount": share,
                }))
        return commands
        