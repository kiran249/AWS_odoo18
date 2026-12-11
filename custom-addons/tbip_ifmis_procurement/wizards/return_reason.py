from odoo import models, fields

class PurchaseRequisitionReturnWizard(models.TransientModel):
    _name = "purchase.requisition.return.wizard"
    _description = "Requisition return Wizard"

    reason = fields.Text(string="Return Reason", required=True)

    def action_confirm_return(self):
        active_id = self.env.context.get('active_id')
        active_model = self.env.context.get('active_model')
        if not active_id or not active_model:
            return {'type': 'ir.actions.act_window_close'}
        record = self.env[active_model].browse(active_id)
        if active_model == 'res.partner':
            record._add_history("Returned", remark=self.reason) if hasattr(record, "_add_history") else None
            if record.operational_status == 'edit':
                record.write({'state': 'draft'})
            else:
                record.write({'state': 'returned'})
        elif active_model == 'purchase.requisition':
            record._add_history("Returned", remark=self.reason) if hasattr(record, "_add_history") else None
            record.write({'agreement_state': 'returned'})
        else:
            record._add_history("Draft", remark=self.reason) if hasattr(record, "_add_history") else None
            record.write({'state': 'draft'})
        return {'type': 'ir.actions.act_window_close'}

