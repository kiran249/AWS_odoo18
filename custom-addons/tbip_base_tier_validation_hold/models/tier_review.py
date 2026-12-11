from odoo import api, fields, models

class TierReview(models.Model):
    _inherit = "tier.review"
        
    status = fields.Selection(
        selection_add=[("hold", "On Hold")],
    )

    hold_comment = fields.Text(string="Hold Comment")
    
    hold_by_user_id = fields.Many2one("res.users",string="On Hold By",readonly=True)
    # un_hold_by_user_id = fields.Many2one("res.users",string="Un Hold By",readonly=True)