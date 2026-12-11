import base64
import io

from odoo import _, fields, models
from odoo.exceptions import UserError

try:
    import openpyxl
except ImportError:
    openpyxl = None


class PaymentStatusImportWizard(models.TransientModel):
    _name = 'payment.status.import.wizard'
    _description = 'Import Payment Status from Excel'

    # Field on payment.order.line used to match a sheet row to a line.
    # bill_no is always populated (unlike the payment name, which is empty
    # until the payment is posted). Switch to your voucher field if you prefer.
    MATCH_FIELD = 'voucher_number'

    file = fields.Binary(string="Excel File")
    filename = fields.Char(string="Update Payment Status",translate=True)
    payment_order_id = fields.Many2one('payment.order', string="Payment Order")

    def download_status_sheet(self):
        return self.payment_order_id.action_export_status_template()

    def action_import(self):
        self.ensure_one()
        if openpyxl is None:
            raise UserError(_("The 'openpyxl' library is required (pip install openpyxl)."))
        if not self.payment_order_id:
            raise UserError(_("Please launch this import from a payment order."))

        # --- read the workbook ---
        try:
            data = base64.b64decode(self.file)
            sheet = openpyxl.load_workbook(io.BytesIO(data), data_only=True).active
        except Exception as e:
            raise UserError(_("Could not read the Excel file: %s") % e)

        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            raise UserError(_("The uploaded sheet is empty."))

        Payment = self.env['account.payment']

        # --- map status label OR key -> key, case-insensitive ---
        selection = dict(Payment._fields['payment_state']._description_selection(self.env))
        status_map = {}
        for key, label in selection.items():
            status_map[key.strip().lower()] = key
            status_map[label.strip().lower()] = key

        lines = self.payment_order_id.payment_request_line_ids

        # --- locate columns from the header row ---
        header = [str(c).strip().lower() if c is not None else '' for c in rows[0]]

        def find_col(*names):
            for n in names:
                if n in header:
                    return header.index(n)
            return None

        # import — column lookup
        ref_idx = find_col('voucher number', 'voucher_number', 'name', 'reference')
        status_idx = find_col('payment status', 'payment_status', 'status')
        amt_idx = find_col('amount received', 'amount_received', 'paid amount')
        if ref_idx is None or status_idx is None:
            raise UserError(_(
                "Sheet must have a Voucher No column and a Payment Status column. "
                "Found: %s") % ", ".join(h for h in header if h))

        # --- process rows ---
        updated, errors = 0, []
        for i, row in enumerate(rows[1:], start=2):  # start=2 = human row number
            ref = row[ref_idx]
            raw_status = row[status_idx]
            if not ref and not raw_status:
                continue  # blank line

            ref = str(ref).strip() if ref is not None else ''
            key = status_map.get(str(raw_status).strip().lower()) if raw_status else None

            if not ref:
                errors.append(_("Row %s: missing bill no.") % i)
                continue
            if not key:
                errors.append(_("Row %s: invalid status '%s'.") % (i, raw_status))
                continue

            line = lines.filtered(
                lambda l: l.payment_request_id.state != 'canceled'
                and (l[self.MATCH_FIELD] or '').strip() == ref)[:1]
            if not line:
                errors.append(_("Row %s: no line for '%s'.") % (i, ref))
                continue

            # update the payment's status
            line.payment_request_id.payment_state = key

            # if payment.order.line has its OWN (non-related) payment_state,
            # uncomment to keep it in sync:
            # line.payment_state = key

            # amount_received lives on the line
            if amt_idx is not None and row[amt_idx] not in (None, ''):
                try:
                    line.amount_received = float(row[amt_idx])
                except (ValueError, TypeError):
                    errors.append(_("Row %s: bad amount '%s'.") % (i, row[amt_idx]))

            updated += 1

        if errors and not updated:
            raise UserError(_("Nothing updated.\n\n%s") % "\n".join(errors))

        msg = _("%s payment(s) updated.") % updated
        if errors:
            msg += _("\n\n%s row(s) skipped:\n%s") % (len(errors), "\n".join(errors))
        return {
        'type': 'ir.actions.client',
        'tag': 'display_notification',
        'params': {
            'title': _("Payment Status Import"),
            'message': msg,
            'type': 'warning' if errors else 'success',
            'sticky': bool(errors),
            'next': {'type': 'ir.actions.act_window_close'},
        },
    }