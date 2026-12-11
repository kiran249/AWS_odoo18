from odoo import api, fields, models


class ReportCoATemplate(models.AbstractModel):
    _name = "report.tbip_account_parent.account_parent_print_template"
    _description = "Chart of account Hierarchy Report"

    def _get_report_values(self, docids, data=None):
        return {
            'doc_ids': docids,
            'doc_model': data.get('context', {}).get('active_model'),
            'data': data.get('data', {}),
        }