# -*- coding: utf-8 -*-
from odoo import api, models


class ReportBudgetPreprationStatusPdf(models.AbstractModel):
    _name = "report.tbip_budget_prepration_status_report.report_bpsr_pdf"
    _description = "Budget Preparation Status Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        return {
            "doc_ids": docids,
            "doc_model": "tbip.budget.prepration.status.report",
            "report": self.env["tbip.budget.prepration.status.report"]._get_print_data(
                data.get("options") or {}
            ),
        }
