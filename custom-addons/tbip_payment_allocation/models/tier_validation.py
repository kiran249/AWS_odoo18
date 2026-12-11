from odoo import models, fields,api, _
from odoo.exceptions import UserError, ValidationError



class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'



    def request_validation(self):
        res = super(TierValidation, self).request_validation()
        for rec in self:
            if rec._name == "account.payment":
                if not rec.show_write_off and rec.due_line_ids:
                    if rec.all_amount != rec.amount:
                        raise UserError(_("Allocated amount must be equal to payment amount!"))

        return res
