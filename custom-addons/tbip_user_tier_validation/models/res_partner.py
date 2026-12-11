from odoo import api, models ,fields,_
from odoo.exceptions import UserError



class ResPartner(models.Model):
    _inherit = "res.partner"
    
    
    
    def toggle_active(self):
        if not self.env.user.has_group('tbip_user_tier_validation.group_allow_user_archive'):
            raise UserError(
                _("You are not allowed to archive this Partner.\n"
                  "Only users in the 'Allow Users Archive/Unarchive' group can perform this action.")
            )
        return super().toggle_active()
    
    
    