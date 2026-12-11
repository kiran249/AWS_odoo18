from odoo import models,fields,api,_
from datetime import datetime


class TierForwardWizard(models.TransientModel):
    _inherit = "tier.validation.forward.wizard"


    excluded_user_domain = fields.Char()
    
    
    
    
    # @api.model
    # def default_get(self, fields_list):
    #     res = super().default_get(fields_list)
    #     domain = [('state', '=', 'active')]
    #
    #     active_model = self.env.context.get("active_model")
    #     active_id = self.env.context.get("active_id")
    #
    #     if active_model and active_id:
    #         reviews = self.env['tier.review'].search([
    #             ('model', '=', active_model),
    #             ('res_id', '=', active_id)
    #         ])
    #
    #         review_users = reviews.mapped('reviewer_id.id')
    #         definition_ids = reviews.mapped('definition_id').ids
    #
    #         escalation_users = self.env['tier.review.escalation'].search([
    #             ('definition_id', 'in', definition_ids)
    #         ]).mapped('user_id.id')
    #
    #         excluded_ids = list(set(review_users + escalation_users))
    #
    #         if excluded_ids:
    #             domain.append(('id', 'not in', excluded_ids))
    #
    #     res['excluded_user_domain'] = str(domain)
    #     return res
    
    
    
    
    
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        domain = [('state', '=', 'active')]
    
        active_model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")
    
        if not (active_model and active_id):
            res['excluded_user_domain'] = domain
            return res
    
        record = self.env[active_model].browse(active_id)
    
        
        reviews = self.env['tier.review'].search([
            ('model', '=', active_model),
            ('res_id', '=', active_id)
        ])
        reviewer_ids = reviews.mapped('reviewer_id.id')

        escalation_ids = self.env['tier.review.escalation'].search([
            ('definition_id', 'in', reviews.mapped('definition_id').ids)
        ]).mapped('user_id.id')
        forwarded_reviews = reviews.filtered(lambda r: r.forwarded_user_id)
        forwarded_ids = forwarded_reviews.mapped('reviewer_id').ids

        excluded_ids = set(reviewer_ids + escalation_ids) - set(forwarded_ids)

    
        if excluded_ids:
            domain.append(('id', 'not in', list(set(excluded_ids))))
    
        domain.append(('id', '!=', self.env.user.id))

        # Access check
        users = self.env['res.users'].search([]).filtered(
            lambda u: self.env[active_model].with_user(u)
            .check_access_rights('read', raise_exception=False)
            and self.env[active_model].with_user(u)
            .check_access_rights('write', raise_exception=False)
        )
        # users = self.env['res.users'].search([]).filtered(
        #     lambda u: self.env[active_model].with_user(u)
        #     .check_access('read', raise_exception=False)
        #     and self.env[active_model].with_user(u)
        #     .check_access('write', raise_exception=False)
        # )
        # Segment matching
        segment_fields = [
            f"segment{i}"
            for i in range(1, 11)
            if f"segment{i}" in record._fields
        ]
    
        if segment_fields:
            users = users.filtered(
                lambda u: all(
                    getattr(record, seg).id in getattr(u, f"allowed_{seg}_ids").ids
                    for seg in segment_fields
                    if getattr(record, seg)
                )
            )
        domain.append(('id', 'in', users.ids))
    
        res['excluded_user_domain'] = domain
        return res






    
    
    def add_forward(self):
        res = super().add_forward()
        review = self.env['tier.review'].search(
            [
                ('model', '=', self.res_model),
                ('res_id', '=', self.res_id),
            ],
            order='id desc',
            limit=1
        )
    
        if review:
            review._notify_forwarded_reviews(
                reviews=review,
                forward_user=self.forward_reviewer_id
            )
            
    
        return res

    
    