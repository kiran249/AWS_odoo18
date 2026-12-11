import json
import logging
import uuid

from odoo import fields, models

_logger = logging.getLogger(__name__)


class RevenueReceiptAsycuda(models.Model):
    _inherit = "revenue.receipt"


    # --- Fields unique to ASYCUDA Daily Revenue (Section 7.1 / INT002.01) ---
    asycuda_tax_code = fields.Char(
        string="ASYCUDA Tax Code",
        help="Raw tax_code as sent by ASYCUDA. Mapped into revenue_code "
             "as-is for now - see note above re: no confirmed master "
             "data table yet, same placeholder treatment as TaxRIS.",
    )
    collection_centre = fields.Char(string="Collection Centre")
    bank_name = fields.Char(
        string="Bank Name (as sent by ASYCUDA)",
        help="ASYCUDA sends a bank NAME, not a code (unlike TaxRIS, "
             "which sends bank_code directly). The controller resolves "
             "this to an account.journal by name and stores the "
             "resulting code in the existing bank_code field.",
    )
    currency_purpose = fields.Selection(
        [("USD", "USD"), ("USP", "USP"), ("USG", "USG")],
        string="Currency Purpose",
        help="Optional per spec. Blank is valid when currency is USD "
             "for non-purpose cases.",
    )
    payment_reference_number = fields.Char(
        string="Payment Reference Number",
        copy=False,
        help="ASYCUDA's globally unique transaction identifier. Plays "
             "the same role for ASYCUDA that receipt_id/refund_id play "
             "for TaxRIS: the business-duplicate key (VR-R04/VR-F04).",
    )

    # --- ASYCUDA integration status (parallel to taxris_status) ---
    asycuda_status = fields.Selection(
        [
            ("not_sent", "Not Sent"),
            ("pending", "Pending"),
            ("confirmed", "Confirmed to ASYCUDA"),
            ("rejected", "Rejected by ASYCUDA"),
            ("error", "Integration Error"),
        ],
        string="ASYCUDA Status",
        default="not_sent",
        copy=False,
        tracking=True,
    )
    asycuda_trace_id = fields.Char(string="ASYCUDA Trace ID", copy=False, readonly=True)
    asycuda_request_payload = fields.Text(string="ASYCUDA Request", copy=False, readonly=True)
    asycuda_response_payload = fields.Text(string="ASYCUDA Response", copy=False, readonly=True)
    asycuda_result_message = fields.Text(string="ASYCUDA Result Message", copy=False, readonly=True)
    asycuda_submission_date = fields.Datetime(string="ASYCUDA Submission Date", copy=False, readonly=True)
    asycuda_attempt_count = fields.Integer(string="ASYCUDA Attempt Count", default=0, copy=False, readonly=True)

    # --- Original-receipt linkage for refunds, and business-rule support ---
    asycuda_refund_requested_amount = fields.Monetary(
        string="Refund Amount Requested",
        currency_field="currency_id",
        help="Kept separate from 'amount' so the originally-requested "
             "figure is preserved even if Treasury adjusts amount "
             "during review.",
    )

    revenue_receipt_id = fields.Many2one("revenue.receipt",string="Receipt")

    # ================================================================
    # DETERMINE WHETHER THIS RECORD NEEDS AN ASYCUDA REFUND CONFIRMATION
    # ================================================================

    def _is_asycuda_refund_confirmation_required(self):
        self.ensure_one()
        return (
            self.revenue_type == "asycuda"
            and self.transaction_type == "refund"
        )

    # ================================================================
    # VALIDATE BEFORE SENDING THE CONFIRMATION
    # ================================================================

    def _validate_asycuda_refund_confirmation(self):
        self.ensure_one()

        if not self.payment_reference_number:
            raise ValueError(
                "Cannot confirm refund %s to ASYCUDA.\n\n"
                "Payment Reference Number is required." % self.name
            )
        if not self.tin:
            raise ValueError(
                "Cannot confirm refund %s to ASYCUDA.\n\n"
                "TIN is required." % self.name
            )
        if not self.date:
            raise ValueError(
                "Cannot confirm refund %s to ASYCUDA.\n\n"
                "Collection date is required." % self.name
            )
        if not self.amount or self.amount <= 0:
            raise ValueError(
                "Cannot confirm refund %s to ASYCUDA.\n\n"
                "Amount must be greater than zero." % self.name
            )

    # ================================================================
    # SEND REFUND PAYMENT CONFIRMATION TO ASYCUDA
    # ================================================================

    def action_send_asycuda_refund_confirmation(self):
        """
        Mirrors action_send_to_taxris(): called automatically from
        write() when an ASYCUDA refund becomes 'approved'.

        IMPORTANT ASSUMPTION TO CONFIRM: the design document says this
        confirmation should fire once the refund is actually PAID/
        disbursed, not merely approved. This mirrors your existing
        Mode B precedent (approved -> send to TaxRIS) for consistency,
        but if 'approved' in your workflow does not yet mean "money has
        left the building", move this call to wherever that actually
        happens (e.g. a separate payment-voucher-posted hook) instead.
        """
        self.ensure_one()

        if not self._is_asycuda_refund_confirmation_required():
            return True

        if self.asycuda_status == "confirmed":
            _logger.info("Refund %s is already confirmed to ASYCUDA.", self.name)
            return True

        trace_id = self.asycuda_trace_id or str(uuid.uuid4())
        self.write({
            "asycuda_status": "pending",
            "asycuda_trace_id": trace_id,
            "asycuda_submission_date": fields.Datetime.now(),
            "asycuda_attempt_count": self.asycuda_attempt_count + 1,
        })

        try:
            self._validate_asycuda_refund_confirmation()

            from ..services.asycuda_service import AsycudaService
            service = AsycudaService(self.env)
            result = service.submit_refund_confirmation(self)

            vals = {
                "asycuda_request_payload": json.dumps(result.get("request", {}), indent=4, default=str),
                "asycuda_response_payload": json.dumps(result.get("response", {}), indent=4, default=str),
                "asycuda_result_message": result.get("message"),
            }

            if result.get("success"):
                vals["asycuda_status"] = "confirmed"
                self.write(vals)
                _logger.info("Refund %s successfully confirmed to ASYCUDA.", self.name)
                return True

            vals["asycuda_status"] = "rejected"
            self.write(vals)
            _logger.warning("ASYCUDA rejected refund confirmation %s: %s", self.name, result.get("message"))
            return False

        except Exception as error:
            _logger.exception("Unexpected ASYCUDA error for refund %s", self.name)
            self.write({"asycuda_status": "error", "asycuda_result_message": str(error)})
            raise

    # ================================================================
    # AUTOMATIC CONFIRMATION WHEN APPROVED
    # ================================================================

    def write(self, vals):
        """
        Separate write() override from the TaxRIS one in
        revenue_receipt.py - Odoo chains both through the normal
        inheritance MRO as long as each calls super().write(), so this
        does not replace or conflict with the existing TaxRIS override.
        """
        was_approved = {record.id: record.state == "approved" for record in self}

        result = super().write(vals)

        if vals.get("state") == "approved":
            for record in self:
                if was_approved.get(record.id):
                    continue
                if not record._is_asycuda_refund_confirmation_required():
                    continue
                try:
                    record.action_send_asycuda_refund_confirmation()
                except Exception as error:
                    # Same philosophy as the TaxRIS override: don't block
                    # the approval if ASYCUDA is temporarily unreachable.
                    # The record is left as asycuda_status = 'error' for
                    # retry later.
                    _logger.exception(
                        "Refund %s was approved but ASYCUDA confirmation "
                        "failed: %s", record.name, error,
                    )

        return result