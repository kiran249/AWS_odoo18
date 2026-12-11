# -*- coding: utf-8 -*-
from odoo import api, models


class ReportBudgetCeilingVariancePdf(models.AbstractModel):
    _name = "report.tbip_budget_ceiling_variance_report.report_bcvr_pdf"
    _description = "Budget Ceiling vs Estimate Variance Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        return {
            "doc_ids": docids,
            "doc_model": "tbip.budget.ceiling.variance.report",
            "report": self.env["tbip.budget.ceiling.variance.report"]._get_print_data(
                data.get("options") or {}
            ),
        }