# -*- coding: utf-8 -*-
from odoo import api, models


class ReportBudgetDistributionPdf(models.AbstractModel):
    _name = "report.tbip_budget_distribution_report.report_bdr_pdf"
    _description = "Budget Distribution Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        report = self.env["tbip.budget.distribution.report"]
        return {
            "doc_ids": docids,
            "doc_model": "tbip.budget.distribution.report",
            "report": report._get_print_data(
                data.get("options") or {}, data.get("print_options") or {}
            ),
        }
