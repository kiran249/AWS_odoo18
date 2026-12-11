from odoo import api, models
from odoo.exceptions import UserError


class VendorBillReport(models.AbstractModel):
    _name = 'report.tbip_accounting_reports.vendor_bill_report_pdf'
    _description = 'Vendor Bill Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}

        wizard_id = data.get('wizard_id')

        if not wizard_id and docids:
            wizard_id = docids[0]

        if not wizard_id:
            raise UserError("Vendor Bill Report Wizard ID is missing.")

        wizard = self.env['vendor.bill.report.wizard'].browse(
            wizard_id
        ).exists()

        if not wizard:
            raise UserError("Vendor Bill Report Wizard not found.")

        values = wizard._get_report_values()

        values.update({
            'doc_ids': wizard.ids,
            'doc_model': 'vendor.bill.report.wizard',
            'docs': wizard,
        })

        return values