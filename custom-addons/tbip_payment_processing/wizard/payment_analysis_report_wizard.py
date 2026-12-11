import base64
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class PaymentAnalysisReportWizard(models.TransientModel):
    _name = "payment.analysis.report.wizard"
    _description = "Payment Analysis Report"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    group_by = fields.Selection([
        ("department", "Department (Organization)"),
        ("project", "Project"),
        ("head_of_account", "Head of Account (Expenditure Type)"),
    ], string="Group By", required=True, default="department")

    # optional narrowing filters
    department_id = fields.Many2one("account.analytic.account", string="Department")
    project_id = fields.Many2one("account.analytic.account", string="Project")

    report_file = fields.Binary("Report")
    report_filename = fields.Char()

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise UserError(_("'From' date cannot be after 'To' date."))

    # ---------------------------------------------------------------- data
    def _get_payments(self):
        self.ensure_one()
        domain = [
            ("state", "=", "paid"),
            ("payment_type", "=", "outbound"),
            ("is_payment_request", "=", True),
            ("company_id", "=", self.company_id.id),
            ("date", ">=", self.date_from),
            ("date", "<=", self.date_to),
        ]
        if self.department_id:
            domain.append(("segment1", "=", self.department_id.id))
        if self.project_id:
            domain.append(("segment4", "=", self.project_id.id))
        return self.env["account.payment"].search(domain, order="date, name")

    def _payment_line_vals(self, pay, amount, account=False):
        return {
            "date": pay.date,
            "voucher": pay.name or "",
            "partner": pay.partner_id.display_name or "",
            "bill": pay.bill_id.name or "",
            "account": account.display_name if account else "",
            "memo": pay.memo or "",
            "amount": amount,
        }

    def _get_report_data(self):
        self.ensure_one()
        payments = self._get_payments()
        groups, order = {}, []

        def bucket(key, name):
            if key not in groups:
                groups[key] = {"name": name, "lines": [], "subtotal": 0.0}
                order.append(key)
            return groups[key]

        if self.group_by in ("department", "project"):
            field = "segment1" if self.group_by == "department" else "segment4"
            for pay in payments:
                seg = pay[field]
                g = bucket(seg.id or 0, seg.display_name or _("Unassigned"))
                g["lines"].append(self._payment_line_vals(pay, pay.amount))
                g["subtotal"] += pay.amount
        else:  # head_of_account
            type_labels = dict(self.env["account.account"].fields_get(
                ["account_type"])["account_type"]["selection"])
            for pay in payments:
                bill = pay.bill_id
                exp = bill.invoice_line_ids.filtered(
                    lambda l: l.account_id and l.display_type not in ("line_section", "line_note")
                ) if bill else self.env["account.move.line"]
                base = sum(abs(l.balance) for l in exp)
                if not exp or not base:
                    g = bucket("unclassified", _("Unclassified"))
                    g["lines"].append(self._payment_line_vals(pay, pay.amount))
                    g["subtotal"] += pay.amount
                    continue
                for l in exp:
                    share = pay.amount * (abs(l.balance) / base)
                    grp = l.account_id.group_id
                    if grp:
                        key, name = "g%s" % grp.id, grp.display_name
                    else:
                        key = "t%s" % l.account_id.account_type
                        name = type_labels.get(l.account_id.account_type, l.account_id.account_type)
                    g = bucket(key, name)
                    g["lines"].append(self._payment_line_vals(pay, share, account=l.account_id))
                    g["subtotal"] += share

        group_list = sorted((groups[k] for k in order), key=lambda g: g["name"])
        return {
            "company": self.company_id,
            "currency": self.company_id.currency_id,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "group_by": self.group_by,
            "group_by_label": dict(self._fields["group_by"].selection).get(self.group_by),
            "groups": group_list,
            "grand_total": sum(g["subtotal"] for g in group_list),
        }

    # ---------------------------------------------------------------- action
    def action_generate(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("'From' date cannot be after 'To' date."))
        pdf_content, _dummy = self.env["ir.actions.report"]._render_qweb_pdf(
            "tbip_payment_processing.action_report_payment_analysis", res_ids=self.ids)
        self.report_file = base64.b64encode(pdf_content)
        self.report_filename = "Payment Analysis %s to %s.pdf" % (self.date_from, self.date_to)
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }