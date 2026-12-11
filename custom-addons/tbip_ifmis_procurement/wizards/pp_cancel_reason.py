from odoo import models, fields, _


class ProcurementCancelWizard(models.TransientModel):
    _name = "procurement.cancel.wizard"
    _description = "Procurement Cancel Wizard"
    
    plan_id = fields.Many2one("procurement.plan")
    reason = fields.Char("Reason")

    def action_confirm(self):

        self.plan_id.copy_revision_with_context()

        self.plan_id.sudo().write({
            'state': 'cancel'
        })
        