from odoo import _, api, models
from odoo.exceptions import UserError


class ApprovalHistoryReport(models.AbstractModel):
    _name = 'report.tbip_approval_history_report.approval_history_pdf'
    _description = 'Approval History Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}

        wizard_id = data.get('wizard_id')

        if not wizard_id and docids:
            wizard_id = docids[0]

        if not wizard_id:
            raise UserError(_("Approval History Report Wizard ID is missing."))

        wizard = self.env['tier.approval.history.wizard'].browse(
            wizard_id
        ).exists()

        if not wizard:
            raise UserError(_("Approval History Report Wizard not found."))

        values = wizard._get_report_values()

        values.update({
            'doc_ids': wizard.ids,
            'doc_model': 'tier.approval.history.wizard',
            'docs': wizard,
        })

        return values
