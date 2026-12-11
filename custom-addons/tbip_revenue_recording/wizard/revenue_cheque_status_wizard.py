import base64
from io import BytesIO

import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None


CHEQUE_IMPORT_STATUSES = [
    ("deposited_cleared", "Deposited Cleared"),
    ("deposited_bounced", "Deposited Bounced"),
]

# Template columns (header text is also used to read the file back)
COL_RECEIPT = "Receipt No"
COL_CHEQUE = "Cheque No"
COL_DATE = "Date"
COL_PAYER = "Payer"
COL_AMOUNT = "Amount"
COL_STATUS = "Status"
COL_DESCRIPTION = "Description"
TEMPLATE_HEADERS = [COL_RECEIPT, COL_CHEQUE, COL_DATE, COL_PAYER, COL_AMOUNT, COL_STATUS, COL_DESCRIPTION]


class RevenueChequeStatusWizard(models.TransientModel):
    _name = "revenue.cheque.status.wizard"
    _description = "Cheque Status Export / Import"

    receipt_ids = fields.Many2many("revenue.receipt", string="Cheque Receipts")
    receipt_count = fields.Integer(compute="_compute_receipt_count", string="Cheques in Template")

    template_file = fields.Binary(string="Template", readonly=True, attachment=False)
    template_filename = fields.Char()

    import_file = fields.Binary(string="Filled Template (.xlsx)", attachment=False)
    import_filename = fields.Char()

    @api.depends("receipt_ids")
    def _compute_receipt_count(self):
        for wiz in self:
            wiz.receipt_count = len(wiz.receipt_ids)

    # ---------------------------------------------------------
    # EXPORT
    # ---------------------------------------------------------

    def _generate_template(self):
        self.ensure_one()
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})
        sheet = workbook.add_worksheet("Cheques")

        head_fmt = workbook.add_format({
            "bold": True, "bg_color": "#1F4E78", "font_color": "#FFFFFF",
            "border": 1, "align": "center", "valign": "vcenter",
        })
        cell_fmt = workbook.add_format({"border": 1})
        date_fmt = workbook.add_format({"border": 1, "num_format": "dd/mm/yyyy"})
        amount_fmt = workbook.add_format({"border": 1, "num_format": "#,##0.00"})
        edit_fmt = workbook.add_format({"border": 1, "bg_color": "#FFF2CC"})  # columns to fill

        widths = [18, 18, 14, 35, 16, 22, 45]
        for col, (title, width) in enumerate(zip(TEMPLATE_HEADERS, widths)):
            sheet.write(0, col, title, head_fmt)
            sheet.set_column(col, col, width)
        sheet.freeze_panes(1, 0)

        export_date = fields.Date.context_today(self)
        receipts = self.receipt_ids.sorted(lambda r: (r.date or export_date, r.id))
        for row, rec in enumerate(receipts, start=1):
            sheet.write(row, 0, rec.name or "", cell_fmt)                                      # Receipt No
            sheet.write_string(row, 1, rec.cheque_number or "", cell_fmt)                      # Cheque No
            sheet.write_datetime(row, 2, fields.Datetime.to_datetime(export_date), date_fmt)   # Date
            sheet.write(row, 3, rec.partner_id.display_name or "", cell_fmt)                   # Payer
            sheet.write_number(row, 4, rec.amount or 0.0, amount_fmt)                          # Amount
            sheet.write_blank(row, 5, None, edit_fmt)                                          # Status
            sheet.write_blank(row, 6, None, edit_fmt)                                          # Description

        if receipts:
            # Dropdown for the Status column
            sheet.data_validation(1, 5, len(receipts), 5, {
                "validate": "list",
                "source": [label for _key, label in CHEQUE_IMPORT_STATUSES],
                "error_title": "Invalid status",
                "error_message": "Choose Deposited Cleared or Deposited Bounced.",
            })

        workbook.close()
        self.write({
            "template_file": base64.b64encode(output.getvalue()),
            "template_filename": "cheque_status_%s.xlsx" % export_date.strftime("%Y%m%d"),
        })

    # ---------------------------------------------------------
    # IMPORT
    # ---------------------------------------------------------

    @staticmethod
    def _cell_str(value):
        """Normalise a cell value to a clean string (123456.0 -> '123456')."""
        if value is None:
            return ""
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value).strip()

    def action_import(self):
        self.ensure_one()
        if not self.import_file:
            raise UserError(_("Please upload the filled template."))
        if openpyxl is None:
            raise UserError(_("The Python library 'openpyxl' is required to import .xlsx files."))
        if self.import_filename and not self.import_filename.lower().endswith(".xlsx"):
            raise UserError(_("Please upload an .xlsx file."))

        try:
            workbook = openpyxl.load_workbook(
                BytesIO(base64.b64decode(self.import_file)), read_only=True, data_only=True
            )
        except Exception:
            raise UserError(_("Could not read the file. Please upload the exported .xlsx template."))

        rows = workbook.active.iter_rows(values_only=True)
        header = next(rows, None) or ()
        col = {self._cell_str(h).lower(): idx for idx, h in enumerate(header) if h}
        missing = [h for h in (COL_RECEIPT, COL_CHEQUE, COL_STATUS, COL_DESCRIPTION) if h.lower() not in col]
        if missing:
            raise UserError(_("Missing column(s) in the file: %s") % ", ".join(missing))

        status_map = {}
        for key, label in CHEQUE_IMPORT_STATUSES:
            status_map[key] = key
            status_map[label.lower()] = key

        def get(row, name):
            idx = col[name.lower()]
            return row[idx] if idx < len(row) else None

        Receipt = self.env["revenue.receipt"]
        updates, errors, seen = [], [], set()

        for line_no, row in enumerate(rows, start=2):
            if not row or all(self._cell_str(v) == "" for v in row):
                continue

            receipt_no = self._cell_str(get(row, COL_RECEIPT))
            cheque_no = self._cell_str(get(row, COL_CHEQUE))
            status_raw = self._cell_str(get(row, COL_STATUS))
            description = self._cell_str(get(row, COL_DESCRIPTION))

            if not status_raw:
                continue  # row not filled yet -> leave the cheque unchanged

            status = status_map.get(status_raw.lower())
            if not status:
                errors.append(_("Row %s: invalid status '%s'.") % (line_no, status_raw))
                continue
            if not receipt_no:
                errors.append(_("Row %s: Receipt No is empty.") % line_no)
                continue
            if receipt_no in seen:
                errors.append(_("Row %s: receipt %s appears more than once.") % (line_no, receipt_no))
                continue
            seen.add(receipt_no)

            receipt = Receipt.search([("name", "=", receipt_no)], limit=1)
            if not receipt:
                errors.append(_("Row %s: receipt %s not found.") % (line_no, receipt_no))
                continue
            if (receipt.state != "approved"
                    or receipt.payment_category != "cheque"
                    or receipt.cheque_status != "deposited_not_cleared"):
                errors.append(_("Row %s: receipt %s is not an approved cheque in 'Deposited Not Cleared' status.")
                              % (line_no, receipt_no))
                continue
            if cheque_no and (receipt.cheque_number or "").strip() != cheque_no:
                errors.append(_("Row %s: cheque no %s does not match receipt %s (%s).")
                              % (line_no, cheque_no, receipt_no, receipt.cheque_number or "-"))
                continue

            updates.append((receipt, status, description))

        if errors:
            raise UserError(_("Nothing was imported. Please fix these rows:\n\n%s") % "\n".join(errors))
        if not updates:
            raise UserError(_("No rows with a Status were found in the file."))

        for receipt, status, description in updates:
            vals = {"cheque_status": status}
            if description:
                vals["cheque_description"] = description
            receipt.write(vals)

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("%s cheque(s) updated.") % len(updates),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }