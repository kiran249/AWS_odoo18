import json
import logging
import re
import uuid

from odoo import _, fields, models
from datetime import datetime
from odoo.exceptions import UserError

from odoo.fields import Command

_logger = logging.getLogger(__name__)


def _to_float(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


class TaxrisBillInquiryWizard(models.TransientModel):
    """Step 1: choose Barcode or TIN and call TaxRIS Bill Inquiry.
    Step 2: pick which returned bill(s) to use.

    - Opened WITHOUT receipt_id  -> "Create Receipt(s)" creates a revenue.receipt per ticked bill.
    - Opened WITH receipt_id (from the receipt's own button) -> "Use Selected Bill"
      fills that draft receipt with the ONE ticked bill.
    """

    _name = "taxris.bill.inquiry.wizard"
    _description = "TaxRIS Bill Inquiry"

    receipt_id = fields.Many2one("revenue.receipt", string="Receipt", readonly=True)
    state = fields.Selection(
        [("input", "Input"), ("result", "Result")], default="input",
    )

    inquiry_type = fields.Selection(
        [("barcode", "Barcode (BARCD)"), ("tin", "Taxpayer ID (TIN)")],
        string="Inquire By", required=True, default="barcode",
    )
    barcode = fields.Char(string="Barcode (BARCD)")
    tin = fields.Char(string="TIN")

    trace_id = fields.Char(readonly=True)
    result_code = fields.Char(readonly=True)
    result_message = fields.Char(readonly=True)
    result_count = fields.Integer(string="Bills Returned", readonly=True)
    raw_response = fields.Text(readonly=True)

    line_ids = fields.One2many("taxris.bill.inquiry.wizard.line", "wizard_id", string="Bills")

    # Only used when CREATING receipts (the base receipt needs both).
    journal_id = fields.Many2one("account.journal", string="Bank", domain="[('type', '=', 'bank')]")
    revenue_account_id = fields.Many2one("account.account", string="Revenue Account")

    # ------------------------------------------------------------------
    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Inquire TaxRIS Bill"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _stored_result(self):
        """The Result block of the response saved at inquiry time."""
        from ..services.taxris_service import TaxRISService
        try:
            return TaxRISService.extract_result(json.loads(self.raw_response or "{}"))
        except ValueError:
            return {}

    def action_back(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write({
            "state": "input", "result_code": False, "result_message": False,
            "result_count": 0, "raw_response": False, "trace_id": False,
        })
        return self._reopen()

    # ------------------------------------------------------------------
    # Step 1 -> call TaxRIS
    # ------------------------------------------------------------------
    def action_inquire(self):
        self.ensure_one()

        barcd = (self.barcode or "").strip() if self.inquiry_type == "barcode" else None
        tin = (self.tin or "").strip() if self.inquiry_type == "tin" else None
        if not (barcd or tin):
            raise UserError(_("Enter the barcode or the TIN to inquire."))

        from ..services.taxris_service import TaxRISService

        trace_id = str(uuid.uuid4())
        # Raises UserError on any HTTP / TaxRIS business failure - the wizard
        # simply stays on the input step and the user sees the message.
        data = TaxRISService(self.env).inquire_bill(
            barcd=barcd or None, tin=tin or None,
            trace_id=trace_id, receipt=self.receipt_id,
        )

        result = TaxRISService.extract_result(data)
        bills = TaxRISService.extract_bills(data)
        if not bills:
            raise UserError(_("TaxRIS returned no bill for this inquiry.\n\nResult: %s") % (result.get("MSG") or data))

        try:
            reported = int(result.get("CNT") or len(bills))
        except (TypeError, ValueError):
            reported = len(bills)

        message = result.get("MSG") or ""
        if reported > len(bills):
            message = _("%s - WARNING: TaxRIS reported %s bills but only %s could be read. Check the audit log.") % (
                message, reported, len(bills))

        Receipt = self.env["revenue.receipt"]
        line_vals = []
        for bill in bills:
            barcode = bill.get("BARCD")
            notes = []

    
            existing = Receipt.search(
                [("taxris_bill_barcode", "=", barcode), ("transaction_type", "=", "receipt")], limit=1,
            ) if barcode else Receipt
            if existing:
                notes.append(_("IFMIS receipt already exists: %s") % existing.display_name)

            line_vals.append((0, 0, {
                "selected": True,
                "barcode": barcode,
                "tin": bill.get("TIN"),
                "taxpayer_name": bill.get("TAXR_FUL_NM"),
                "org_cd": bill.get("ORG_CD"),
                "conf_dd": bill.get("CONF_DD"),
                "currency_code": bill.get("CUR_CD"),
                "cur_pay_amt": _to_float(bill.get("CUR_PAY_AMT")),
                "cur_ex_rate": bill.get("CUR_EX_RATE"),
                "pay_amt": _to_float(bill.get("PAY_AMT")),
                "try_rect_dd": bill.get("TRY_RECT_DD"),
                "try_rect_no": bill.get("TRY_RECT_NO"),
                "existing_receipt_id": existing.id if existing else False,
                "note": " | ".join(notes) or False,
                "raw_bill": json.dumps(bill, default=str, ensure_ascii=False),
            }))

        # One clean bill -> pre-tick it. Several bills -> the user must choose.
        if len(line_vals) == 1 and not line_vals[0][2]["note"]:
            line_vals[0][2]["selected"] = True

        self.line_ids.unlink()
        self.write({
            "state": "result",
            "trace_id": trace_id,
            "result_code": result.get("CD"),
            "result_message": message,
            "result_count": reported,
            "raw_response": json.dumps(data, indent=2, default=str, ensure_ascii=False),
            "line_ids": line_vals,
        })
        return self._reopen()

    # ------------------------------------------------------------------
    # Step 2a -> CREATE receipts (no receipt_id)
    # ------------------------------------------------------------------
    def action_create_receipts(self):
        self.ensure_one()

        lines = self.line_ids.filtered("selected")

        if not lines:
            raise UserError(_("Select at least one bill."))

        if not self.journal_id or not self.revenue_account_id:
            raise UserError(_("Select the Bank and the Revenue Account."))

        result = self._stored_result()
        Receipt = self.env["revenue.receipt"]

        # ---------------------------------------------------------
        # STEP 1: Check all selected bills before making changes.
        # ---------------------------------------------------------

        existing_receipts = {}

        for line in lines:
            if not line.barcode:
                raise UserError(_("A selected TaxRIS bill does not have a barcode."))

            existing = Receipt.search([("transaction_type", "=", "receipt"),"|",("taxris_bill_barcode", "=", line.barcode),("receipt_id", "=", line.barcode),],limit=1,)

            if existing:
                existing_receipts[line.id] = existing
                if existing.state != "draft":
                    raise UserError(
                        _(
                            "A receipt already exists for TaxRIS bill "
                            "%(barcode)s.\n\n"
                            "Receipt: %(receipt)s\n"
                            "Current State: %(state)s\n\n"
                            "Only draft receipts can be updated. "
                            "No receipts have been created or updated."
                        )
                        % {"barcode": line.barcode,"receipt": existing.display_name,"state": existing.state,}
                    )

        # ---------------------------------------------------------
        # STEP 2: Prepare, create, or update receipts.
        # ---------------------------------------------------------

        receipts = Receipt
        created_count = 0
        updated_count = 0

        for line in lines:
            existing = existing_receipts.get(line.id)

            # Prepare all receipt values using the latest TaxRIS bill.
            receipt_vals = line._prepare_receipt_vals(self)

            # Prepare the complete TaxRIS response for this bill.
            bill_payload = line._single_bill_payload(result)

            if existing:
                # Replace the old revenue line instead of adding a second one
                receipt_vals["line_ids"] = [Command.clear()] + receipt_vals["line_ids"]

                # Update ALL fields supplied by _prepare_receipt_vals().
                existing.write(receipt_vals)

                # Apply the latest TaxRIS response to the existing receipt.
                existing._apply_taxris_bill_response(bill_payload)

                # Make sure the latest inquiry information is saved.
                existing.write({
                    "taxris_bill_inquired": True,
                    "taxris_trace_id": self.trace_id,
                    "receipt_id": line.barcode,
                    "taxris_bill_barcode": line.barcode,
                })

                receipts |= existing
                updated_count += 1

                _logger.info(
                    "Updated existing draft receipt %s with the latest "
                    "TaxRIS bill information for barcode %s.",existing.display_name,line.barcode,)

            else:
                # No existing receipt: create a new one.
                receipt = Receipt.create(receipt_vals)

                # Apply the complete TaxRIS response.
                receipt._apply_taxris_bill_response(bill_payload)

                receipts |= receipt
                created_count += 1

                _logger.info("Created receipt %s for TaxRIS bill %s.",receipt.display_name,line.barcode,)

        # ---------------------------------------------------------
        # STEP 3: Open the created or updated receipts.
        # ---------------------------------------------------------

        if len(receipts) == 1:
            action = {
                "type": "ir.actions.act_window",
                "name": _("TaxRIS Receipt"),
                "res_model": "revenue.receipt",
                "view_mode": "form",
                "res_id": receipts.id,
            }
        else:
            action = {
                "type": "ir.actions.act_window",
                "name": _("TaxRIS Receipts"),
                "res_model": "revenue.receipt",
                "view_mode": "list,form",
                "domain": [("id", "in", receipts.ids)],
            }

        action["context"] = {**self.env.context,"dialog_size": "large",}

        message = _("Processing completed. Created: %(created)s; Updated: %(updated)s.") % {"created": created_count,"updated": updated_count,}

        action["help"] = message

        return action

    # ------------------------------------------------------------------
    # Step 2b -> FILL the receipt the wizard was opened from
    # ------------------------------------------------------------------
    def action_apply_to_receipt(self):
        self.ensure_one()

        lines = self.line_ids.filtered("selected")
        if len(lines) != 1:
            raise UserError(_("Select exactly one bill to use for this receipt."))
        receipt = self.receipt_id
        if not receipt:
            raise UserError(_("No receipt to apply the bill to."))
        if receipt.state != "draft":
            raise UserError(_("A bill can only be applied to a draft receipt."))

        vals = {"taxris_bill_inquired": True, "taxris_trace_id": self.trace_id}
        if lines.pay_amt:
            vals["amount"] = lines.pay_amt  # must equal TaxRIS PAY_AMT (error 206 otherwise)
        receipt.write(vals)
        receipt._apply_taxris_bill_response(lines._single_bill_payload(self._stored_result()))
        return {"type": "ir.actions.act_window_close"}


class TaxrisBillInquiryWizardLine(models.TransientModel):
    _name = "taxris.bill.inquiry.wizard.line"
    _description = "TaxRIS Bill Inquiry Result Line"

    wizard_id = fields.Many2one("taxris.bill.inquiry.wizard", required=True, ondelete="cascade")
    selected = fields.Boolean(string="Use")

    barcode = fields.Char(string="Barcode")
    tin = fields.Char(string="TIN")
    taxpayer_name = fields.Char(string="Taxpayer")
    org_cd = fields.Char(string="Jurisdiction")
    conf_dd = fields.Char(string="Issued")
    currency_code = fields.Char(string="Cur.")
    cur_pay_amt = fields.Float(string="Foreign Amount")
    cur_ex_rate = fields.Char(string="Rate")
    pay_amt = fields.Float(string="Tax Amount")
    try_rect_dd = fields.Char(string="TaxRIS Receipt Date")
    try_rect_no = fields.Char(string="TaxRIS Receipt No.")
    existing_receipt_id = fields.Many2one("revenue.receipt", string="Existing Receipt")
    note = fields.Char(string="Warning")
    raw_bill = fields.Text()

    def _single_bill_payload(self, result):
        """Result + ONE bill, in the shape revenue.receipt._apply_taxris_bill_response() expects."""
        self.ensure_one()
        return {"Result": dict(result or {}, CNT=1), "TaxBill": json.loads(self.raw_bill or "{}")}

    def _prepare_receipt_vals(self, wizard):
        self.ensure_one()

        tin_digits = re.sub(r"\D", "", self.tin or "")
        partner = (self.env["res.partner"].search([("vat", "=", tin_digits)], limit=1)if tin_digits else False)

        # Convert TaxRIS CONF_DD from DD/MM/YYYY to YYYY-MM-DD
        receipt_date = False
        if self.conf_dd:
            try:
                receipt_date = fields.Date.to_string(datetime.strptime(self.conf_dd, "%d/%m/%Y").date())
            except ValueError:
                raise UserError(_("Invalid TaxRIS confirmation date: %s") % self.conf_dd)

        return {
            "source_type": "treasury",
            "transaction_type": "receipt",
            "revenue_type": "taxris",
            "state": "draft",
            "date": receipt_date or fields.Date.context_today(self),
            "partner_id": partner.id if partner else False,
            "tin": self.tin,
            #"amount": self.pay_amt,
            "description": _("TaxRIS bill %s - %s") % (
                self.barcode,
                self.taxpayer_name or "",
            ),
            "journal_id": wizard.journal_id.id,
            #"revenue_account_id": wizard.revenue_account_id.id,
            "receipt_id": self.barcode,
            "taxris_bill_inquired": True,
            "taxris_trace_id": wizard.trace_id,
            "line_ids": [Command.create({
                "revenue_account_id": wizard.revenue_account_id.id,
                "description": _("TaxRIS bill %s") % self.barcode,
                "amount": self.pay_amt,
            })],
        }