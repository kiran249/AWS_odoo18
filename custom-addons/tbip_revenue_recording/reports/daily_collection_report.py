from odoo import api, models


class DailyCollectionReport(models.AbstractModel):

    _name = "report.tbip_revenue_recording.daily_collection_report_template"
    _description = "Daily Collections Report"


    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env["daily.collection.report.wizard"].browse(docids)
        values = docs._get_report_values()
        values.update({
            "doc_ids": docids,
            "doc_model": "daily.collection.report.wizard",
            "docs": docs,
        })
        return values