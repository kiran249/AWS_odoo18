from odoo import models, fields, api,_
from lxml import etree
import json
from odoo.exceptions import AccessDenied
from odoo.exceptions import UserError

class ResUsers(models.Model):
    _inherit = "res.users"
    
    
    
    
    pending_tier_review_count = fields.Integer(
            string="Pending Reviews",
            compute='_compute_pending_tier_review_count'
        )
    tier_correction_count = fields.Integer(
        string="Corrections",
        compute="_compute_tier_correction_count",
    )
    tier_definition_count = fields.Integer(
        string="Tier Definitions",
        compute="_compute_tier_definition_count",
    )

    def _compute_tier_definition_count(self):
        TierDefinition = self.env['tier.definition']
        for user in self:
            user.tier_definition_count = TierDefinition.search_count([
                ('reviewer_id', '=', user.id),
            ])

    def action_open_tier_definitions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Tier Definitions'),
            'res_model': 'tier.definition',
            'view_mode': 'list,form',
            'domain': [
                ('reviewer_id', '=', self.id),
            ],
        }
    


    def _compute_pending_tier_review_count(self):
        TierReview = self.env['tier.review']
        for user in self:
            user.pending_tier_review_count = TierReview.search_count([
                ('todo_by', '=', user.name),
                ('status', 'in', ['pending', 'waiting']),
                ('res_id', '!=', 0),
            ])

    def action_open_pending_tier_reviews(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pending Tier Reviews'),
            'res_model': 'tier.review',
            'view_mode': 'list,form',
            'domain': [
                ('todo_by', '=', self.name),
                ('status', 'in', ['pending', 'waiting']),
                ('res_id', '!=', 0),
            ],
            'context': {
                'default_todo_by': self.id,
            }
        }
    
    
    def _compute_tier_correction_count(self):
        TierCorrection = self.env['tier.correction']
        for user in self:
            user.tier_correction_count = TierCorrection.search_count([
                ('old_reviewer_ids', 'in', user.id),
            ])

    def action_open_tier_corrections(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Tier Corrections'),
            'res_model': 'tier.correction',
            'view_mode': 'list,form',
            'domain': [
                ('old_reviewer_ids', 'in', self.id),
            ],
        }









    