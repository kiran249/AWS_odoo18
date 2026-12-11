from odoo import fields, models, api, _


class ValidationReturnWizard(models.TransientModel):
    _inherit = "tier.validation.return.wizard"
    _description = "Return Wizard"
    
    
    def add_return(self):
        res = super().add_return()
        active_model = self.env.context.get("active_model")
        active = self.env[active_model].browse(self.env.context.get("active_id"))
        pending = active.review_ids.filtered(lambda r: r.reviewer_id.id == self.return_reviewer_id.id and r.status == "pending")
        if pending:
            pending._delegate_return_reviews(pending)
        return res


   