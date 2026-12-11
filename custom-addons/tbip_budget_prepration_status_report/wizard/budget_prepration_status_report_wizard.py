# -*- coding: utf-8 -*-
import base64

from odoo import api, fields, models
from odoo.exceptions import UserError

REPORT_MODEL = "tbip.budget.prepration.status.report"
XLSX_MIMETYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


class BudgetPreprationStatusReportWizard(models.TransientModel):
    _name = "tbip.budget.prepration.status.report.wizard"
    _description = "Budget Preparation Status Report Wizard"

    company_id = fields.Many2one(
        "res.company", string="Company", required=True,
        default=lambda self: self.env.company,
    )
    fiscal_year_id = fields.Many2one(
        "account.fiscal.year", string="Budget Year",
        domain="[('company_id', '=', company_id)]",
        help="Optional. Leave empty to include every Budget Year.",
    )
    # Organisation = Segment 1 of the analytic structure
    organisation_id = fields.Many2one(
        "account.analytic.account", string="Organisation",
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Optional. The selected Organisation and all its child "
             "Organisations are reported. Leave empty for all Organisations.",
    )
    ceiling_type = fields.Selection(
        selection="_selection_ceiling_type", string="Ceiling Type",
        help="Optional. Leave empty to include every Ceiling Type.",
    )
    status = fields.Selection(
        selection="_selection_status", string="Status",
        help="Optional. Leave empty to include every status.",
    )

    # Wizard state / output (same flow as the Approval History Report)
    state = fields.Selection(
        [("filters", "Filters"), ("preview", "Preview")],
        string="Wizard State", default="filters", required=True,
    )
    preview_html = fields.Html(string="Report Preview", sanitize=False)

    @api.model
    def _selection_ceiling_type(self):
        return self.env[REPORT_MODEL]._get_ceiling_type_selection()

    @api.model
    def _selection_status(self):
        return self.env[REPORT_MODEL]._get_status_selection()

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
            "ceiling_type": self.ceiling_type or False,
            "status": self.status or False,
        }

    # ------------------------------------------------------------------
    # Preview / Print PDF / Export Excel (inside the wizard)
    # ------------------------------------------------------------------
    def _reopen_action(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Budget Preparation Status Report"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
            "context": {"dialog_size": "extra-large"},
        }

    def action_preview(self):
        self.ensure_one()
        Report = self.env[REPORT_MODEL]
        data = Report._get_print_data(self._get_report_options())
        if data["empty"]:
            raise UserError(self.env._("No Budget Preparation found for the selected criteria."))
        self.preview_html = self.env["ir.qweb"]._render(
            "tbip_budget_prepration_status_report.report_bpsr_preview",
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