# -*- coding: utf-8 -*-
import base64

from odoo import api, fields, models
from odoo.exceptions import UserError

REPORT_MODEL = "tbip.budget.ceiling.variance.report"
XLSX_MIMETYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


class BudgetCeilingVarianceReportWizard(models.TransientModel):
    _name = "tbip.budget.ceiling.variance.report.wizard"
    _description = "Budget Ceiling vs Estimate Variance Report Wizard"

    company_id = fields.Many2one(
        "res.company", string="Company", required=True,
        default=lambda self: self.env.company,
    )
    fiscal_year_id = fields.Many2one(
        "account.fiscal.year", string="Budget Year", required=True,
        domain="[('company_id', '=', company_id)]",
        help="Budget Year of the preparations to report.",
    )
    # Organisation = Segment 1 of the analytic structure
    organisation_id = fields.Many2one(
        "account.analytic.account", string="Organisation",
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Optional. The selected Organisation and all its child "
             "Organisations are reported. Leave empty for all Organisations.",
    )
    ceiling_type_id = fields.Many2one(
        "budget.ceiling.type", string="Ceiling Type",
        help="Optional. Leave empty to include every Ceiling Type.",
    )
    account_id = fields.Many2one(
        "account.account", string="Account",
        context={"show_parent_account": True},
        help="Optional. Leave empty to include every Account.",
    )

    # Wizard state / output (same flow as the Approval History Report)
    state = fields.Selection(
        [("filters", "Filters"), ("preview", "Preview")],
        string="Wizard State", default="filters", required=True,
    )
    preview_html = fields.Html(string="Report Preview", sanitize=False)

    # Hidden on the form. Kept in sync with the global (systray) monetary
    # format dropdown by static/src/js/ceiling_variance_monetary_format.js
    # and passed to the preview, PDF and Excel through the options.
    monetary_format = fields.Selection(
        selection=[
            ("default", "Default"),
            ("k", "K"),
            ("m", "M"),
            ("b", "B"),
        ],
        string="Monetary Format",
        default=lambda self: (
            self.env.context.get("monetary_format")
            if self.env.context.get("monetary_format") in ("default", "k", "m", "b")
            else "default"
        ),
    )

    @api.onchange("company_id")
    def _onchange_company_id(self):
        if self.fiscal_year_id and self.fiscal_year_id.company_id != self.company_id:
            self.fiscal_year_id = False

    def _get_report_options(self):
        self.ensure_one()
        return {
            "company_id": self.company_id.id,
            "fiscal_year_id": self.fiscal_year_id.id or False,
            "organisation_id": self.organisation_id.id or False,
            "ceiling_type_id": self.ceiling_type_id.id or False,
            "account_id": self.account_id.id or False,
            "monetary_format": self.monetary_format or "default",
        }

    # ------------------------------------------------------------------
    # Preview / Print PDF / Export Excel
    # ------------------------------------------------------------------
    def _reopen_action(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Budget Ceiling vs Estimate Variance Report"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
            "context": {"dialog_size": "extra-large"},
        }

    def action_preview(self):
        self.ensure_one()
        data = self.env[REPORT_MODEL]._get_print_data(self._get_report_options())
        if data["empty"]:
            raise UserError(self.env._("No Budget Preparation lines found for the selected criteria."))
        self.preview_html = self.env["ir.qweb"]._render(
            "tbip_budget_ceiling_variance_report.report_bcvr_preview",
            {"report": data},
        )
        self.state = "preview"
        return self._reopen_action()

    def action_back(self):
        self.ensure_one()
        self.state = "filters"
        return self._reopen_action()

    def action_print_pdf(self):
        self.ensure_one()
        return self.env[REPORT_MODEL].action_print_pdf(self._get_report_options())

    def action_export_excel(self):
        self.ensure_one()
        content, filename = self.env[REPORT_MODEL].get_xlsx_report(
            self._get_report_options()
        )
        # explicit spreadsheet mimetype so it does not open as a zip
        attachment = self.env["ir.attachment"].create({
            "name": filename,
            "type": "binary",
            "datas": base64.b64encode(content),
            "mimetype": XLSX_MIMETYPE,
            "res_model": self._name,
            "res_id": self.id,
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }