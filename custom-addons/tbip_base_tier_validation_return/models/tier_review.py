# Copyright 2020 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class TierReview(models.Model):
    _inherit = "tier.review"
    

    
    status = fields.Selection(
        selection_add=[("returned", "Returned")],
    )
    
    returned_to_user_id = fields.Many2one("res.users",string="Returned To",readonly=True)
