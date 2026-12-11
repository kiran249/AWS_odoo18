from odoo import models, fields,api
from odoo.exceptions import ValidationError


class TierDefinition(models.Model):
    _inherit = 'tier.definition'
    
    
    
    
    review_escalation_ids=fields.One2many('tier.review.escalation','definition_id',string="Escalation")

    
    # @api.onchange('review_escalation_ids')
    # def _onchange_review_escalation_ids(self):
    #     for idx, line in enumerate(self.review_escalation_ids, start=1):
    #         line.sequence = idx
    
    # @api.constrains('reviewer_id')
    # def _check_reviewer_change_with_escalation_or_pending(self):
    #     for rec in self:
    #         if not rec._origin:
    #             print("000000000000000000000000000000000000000000000000")
    #             continue
    #
    #
    #         if rec.reviewer_id != rec._origin.reviewer_id:
    #             print("11111111111111111111111111111111111111111111",rec.reviewer_id,rec._origin.reviewer_id)
    #             if rec.review_escalation_ids:
    #                 raise ValidationError(
    #                     "You cannot change the Reviewer because escalation lines already exist."
    #                 )
    #
    #             pending_reviews = self.env['tier.review'].search([
    #                 ('definition_id', '=', rec.id),
    #                 ('state', 'in', ['pending', 'waiting'])
    #             ], limit=1)
    #
    #             if pending_reviews:
    #                 raise ValidationError(
    #                     "You cannot change the Reviewer because there are "
    #                     "pending or waiting reviews for this definition."
    #                 )
    
    
    
    def write(self, vals):
        for rec in self:   
            reviewer_being_changed = (
                'reviewer_id' in vals and
                rec.reviewer_id.id != vals.get('reviewer_id')
            )
    
            if reviewer_being_changed:
                escalation_commands = vals.get('review_escalation_ids', [])
    
                if 'review_escalation_ids' not in vals:
                    escalation_will_exist = bool(rec.review_escalation_ids)
                else:
                    escalation_will_exist = bool(
                        rec.review_escalation_ids.filtered(
                            lambda l: l.id not in [
                                cmd[1] for cmd in escalation_commands
                                if cmd[0] == 2
                            ]
                        )
                    )
    
                if escalation_will_exist:
                    raise ValidationError(
                        "Escalation exist for this definition. Remove it and try again!"
                    )
                    
                pending_reviews = self.env['tier.review'].search([
                    ('definition_id', '=', rec.id),
                    ('status', 'in', ['pending', 'waiting']),
                ], limit=1)
    
                if pending_reviews:
                    raise ValidationError(
                        "You cannot modify the reviewer because there are "
                        "pending or waiting reviews linked to it. "
                        "Please complete or cancel those reviews first!"
                    )
    
        return super().write(vals)
            
    
    
        
        


class TierReviewEscalation(models.Model):
    _name = 'tier.review.escalation' 
    _description = 'Tier Review Escalation'
    _order = 'sequence'

    sequence=fields.Integer(string="Sequence",default=1)
    seq=fields.Integer(string="Seq")
    user_id=fields.Many2one('res.users',string="User")
    hours=fields.Integer(string="Hours")
    days=fields.Integer(string="Days")
    minutes=fields.Float("Min.", default=0.0)
    seconds=fields.Float("Sec.", default=0.0)
    comment=fields.Char(string="Comment")
    definition_id=fields.Many2one('tier.definition',string="Definition")
    user_domain = fields.Char(
        compute='_compute_user_domain',
        store=False
    )
    
    
    
    
    
    @api.constrains('user_id', 'definition_id')
    def _check_duplicate_user(self):
        for rec in self:
            if not rec.user_id or not rec.definition_id:
                continue

            domain = [
                ('user_id', '=', rec.user_id.id),
                ('definition_id', '=', rec.definition_id.id),
                ('id', '!=', rec.id),
            ]

            if self.search_count(domain):
                raise ValidationError(
                    f" The User {rec.user_id.name} is already in this escalation table!"
                )
                
                
    
    @api.depends('definition_id')
    def _compute_user_domain(self):
        for rec in self:
            domain = [('state', '=', 'active'),('sub_status_id.status_type', '=', 'active')]
    
            if not rec.definition_id or not rec.definition_id.model_id:
                rec.user_domain = str(domain)
                continue
    
            definition = rec.definition_id
            model_name = definition.model_id.model
    
    
            users = self.env['res.users'].search(domain)
    
    
            users = users.filtered(
                lambda u:
                    self.env[model_name].with_user(u)
                    .check_access_rights('read', raise_exception=False)
                    and self.env[model_name].with_user(u)
                    .check_access_rights('write', raise_exception=False)
            )
    
    
            segment_fields = [
                f'segment{i}'
                for i in range(1, 11)
                if f'segment{i}' in definition._fields
            ]
    
            
            if segment_fields:
                has_any_segment = any(getattr(definition, seg) for seg in segment_fields)
                users = users.filtered(
                    lambda u, has_any=has_any_segment:
                    u.id == 2 or all(
                        (
                            getattr(definition, seg).id
                            in getattr(u, f'allowed_{seg}_ids').ids
                            if getattr(definition, seg)
                            else (not getattr(u, f'allowed_{seg}_ids') if has_any else True)
                        )
                        for seg in segment_fields
                    )
                )
    
    
            if definition.reviewer_id:
                users = users.filtered(
                    lambda u: u.id != definition.reviewer_id.id
                )
    
            
            if rec.definition_id:
                sibling_lines = rec.definition_id.review_escalation_ids.filtered(
                    lambda l: l.id != rec._origin.id and l.user_id
                )
                already_selected_ids = sibling_lines.mapped('user_id').ids
                users = users.filtered(lambda u: u.id not in already_selected_ids)
            
            # final domain
            rec.user_domain = str(
                [('id', 'in', users.ids)] if users else [('id', '=', False)]
            )
    
    


                
                
    
    
    
    