# -*- coding: utf-8 -*-
from odoo import api, models


class ReportEbfPdf(models.AbstractModel):
    _name = "report.tbip_extra_budgetary_fund_report.report_ebf_pdf"
    _description = "Extra Budgetary Fund Report PDF"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        return {
            "doc_ids": docids,
            "doc_model": "tbip.ebf.report",
            "report": self.env["tbip.ebf.report"]._get_print_data(
                data.get("options") or {}, data.get("print_options") or {}
            ),
        }