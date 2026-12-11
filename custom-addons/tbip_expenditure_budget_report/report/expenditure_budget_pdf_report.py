# -*- coding: utf-8 -*-
from odoo import api, models


class ReportExpenditureBudgetPdf(models.AbstractModel):
    _name = "report.tbip_expenditure_budget_report.exp_pdf"
    _description = "Expenditure Budget Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        return {
            "doc_ids": docids,
            "doc_model": "tbip.expenditure.budget.report",
            "report": self.env["tbip.expenditure.budget.report"]._get_print_data(
                data.get("options") or {}, data.get("print_options") or {}
            ),
        }
