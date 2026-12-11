from odoo import models, fields

class PurchaseRequisitionRejectWizard(models.TransientModel):
    _name = "purchase.requisition.reject.wizard"
    _description = "Requisition Reject Wizard"

    reason = fields.Text(string="Reject Reason", required=True)


    def action_confirm_reject(self):
        active_id = self.env.context.get('active_id')
        active_model = self.env.context.get('active_model')
        if not active_id or not active_model:
            return {'type': 'ir.actions.act_window_close'}
        record = self.env[active_model].browse(active_id)
        record._add_history("Reject", remark=self.reason)
        vals = {}
        if active_model == 'res.partner':
            if record.operational_status == 'edit':
                record.write({'state': 'draft'})
            else:
                record.write({'state': 'returned'})
        elif active_model == "purchase.requisition":
            vals["agreement_state"] = "rejected"
        else:
            vals["state"] = "rejected"
        record.write(vals)
        return {'type': 'ir.actions.act_window_close'}