# Copyright 2017-19 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

import pytz

from odoo import api, fields, models,_
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class TierReview(models.Model):
    _inherit = "tier.review"
    

    
    

    def action_open_reassign_user_wizard(self):
        reviewer_ids = self.mapped('reviewer_id').ids
        default_reviewer_id = reviewer_ids[0] if len(set(reviewer_ids)) == 1 else False
    
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reassign Reviewer'),
            'res_model': 'reassign.user.wiz',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': 'tier.review',
                'active_ids': self.ids,
                'default_old_reviewer_id': default_reviewer_id,
            }
        }

    