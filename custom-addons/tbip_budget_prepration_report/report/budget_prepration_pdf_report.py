# -*- coding: utf-8 -*-
from odoo import api, models


class ReportBudgetPreprationPdf(models.AbstractModel):
    _name = "report.tbip_budget_prepration_report.report_bpr_pdf"
    _description = "Budget Preparation Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        report = self.env["tbip.budget.prepration.report"]
        return {
            "doc_ids": docids,
            "doc_model": "tbip.budget.prepration.report",
            "report": report._get_print_data(
                data.get("options") or {}, data.get("print_options") or {}
            ),
        }