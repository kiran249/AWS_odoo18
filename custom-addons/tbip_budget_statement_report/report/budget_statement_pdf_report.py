# -*- coding: utf-8 -*-
from odoo import api, models


class ReportBudgetStatementPdf(models.AbstractModel):
    _name = "report.tbip_budget_statement_report.report_bsr_pdf"
    _description = "Budget Statement Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        report = self.env["tbip.budget.statement.report"]
        return {
            "doc_ids": docids,
            "doc_model": "tbip.budget.statement.report",
            "report": report._get_print_data(
                data.get("options") or {}, data.get("print_options") or {}
            ),
        }
