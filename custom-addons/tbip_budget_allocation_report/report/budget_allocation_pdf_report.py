# -*- coding: utf-8 -*-
from odoo import api, models


class ReportBudgetAllocationPdf(models.AbstractModel):
    _name = "report.tbip_budget_allocation_report.report_bar_pdf"
    _description = "Budget Allocation Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        report = self.env["tbip.budget.allocation.report"]
        return {
            "doc_ids": docids,
            "doc_model": "tbip.budget.allocation.report",
            "report": report._get_print_data(
                data.get("options") or {}, data.get("print_options") or {}
            ),
        }
