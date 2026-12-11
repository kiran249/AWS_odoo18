from odoo import models, fields, api,_
from datetime import datetime
import pytz
from odoo.exceptions import ValidationError
from ast import literal_eval

class TierReview(models.Model):
    _inherit = 'tier.review'

    delegation_id = fields.Many2one(
           'user.delegation',
           string="Delegation",
           index=True,
           copy=False,
           ondelete='set null',
       )
    delegated_document = fields.Char(
        string="Document",
        compute="_compute_delegated_document",
    )


    def _compute_delegated_document(self):
        for rec in self:
            name = False
            if rec.model and rec.res_id and rec.model in self.env:
                document = self.env[rec.model].sudo().browse(rec.res_id)
                if document.exists():
                    name = document.display_name
            rec.delegated_document = name

    def action_open_delegated_document(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.model,
            'res_id': self.res_id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def _delegation_domain_match(self, delegation, record):
        if not delegation.definition_domain:
            return True
        try:
            domain = literal_eval(delegation.definition_domain)
        except Exception:
            return False
        dom = bool(record.search(domain + [('id', '=', record.id)], limit=1))
        return dom

    
    

    def _segments_match(self, delegation, record):
        """Compare the delegation's segments with the document's.
        A segment field the document's model doesn't have is treated as empty,
        so models with only some (or none) of the segment fields don't crash."""
        for i in range(1, 11):
            field_name = f'segment{i}'

            del_value = delegation[field_name].id or False

            field = record._fields.get(field_name)
            if field and field.type == 'many2one':
                rec_value = record[field_name].id or False
            else:
                rec_value = False

            if del_value != rec_value:
                return False
        return True
    
    

    @api.model
    def _delegate_return_reviews(self, review):
        now = fields.Datetime.now()
        NO_SEGMENT_MODELS = [
            "budget.budget",
            "res.partner",
            "res.users",
            "cash.plan",
            "purchase.requisition",
            "hr.employee",
        ]
    
        pending_reviews = review
        
    
        for review in pending_reviews:
            reviewer = review.reviewer_id
            
            if not reviewer or not reviewer.has_group('tbip_user_delegation.group_allow_delegation'):
                continue
    
            parent_record = self.env[review.model].browse(review.res_id)
            if not parent_record.exists():
                continue
    
            delegations = reviewer.user_delegation_ids.filtered(
                lambda d:
                    d.state == 'approved'
                    and d.model_id.model == review.model
                    and d.date_from <= now <= d.date_to

            ).sorted('sl_no')
            if delegations and review.model not in NO_SEGMENT_MODELS:
                for delegation in delegations:
                    # if not self._segments_match(delegation, parent_record):
                    if (not self._segments_match(delegation, parent_record) or not self._delegation_domain_match(delegation, parent_record)):
                        delegations = delegations - delegation
            # else:
            #     raise ValidationError(_(
            #             "Delegation is enabled for user '%s', but no matching delegation "
            #             "was found for the selected segments."
            #         ) % reviewer.name)
            
            if delegations:
                
                applied_delegation = delegations[0]
                delegation_user = applied_delegation.delegate_to_user_id
                
            # elif review.model in NO_SEGMENT_MODELS:
            #     continue
            else:
                continue
                # raise ValidationError(_(
                #         "Delegation is enabled for user '%s', but no matching delegation "
                #         "was found for the selected segments."
                #     ) % reviewer.name)

            
            comment_text = _(
                "Delegated to %(user)s",
                user=delegation_user.name
            )
            
    
            comment_wizard = self.env['comment.wizard'].with_user(reviewer).sudo().create({
                'res_id': parent_record.id,
                'res_model': parent_record._name,
                'review_ids': [(6, 0, [review.id])],
                'comment': comment_text,
                'validate_reject': 'forward',
            })
    
            forward_wizard = self.env['tier.validation.forward.wizard'].with_user(reviewer).with_context(
                comment_id=comment_wizard.id,
                is_delegation=True,
            ).sudo().create({
                'res_model': parent_record._name,
                'res_id': parent_record.id,
                'forward_reviewer_id': delegation_user.id,
                'forward_description': _('Delegated to %s') % delegation_user.name,
                'has_comment': True,
                'approve_sequence': True,
            })
    
            forward_wizard.add_forward()
            delegated_review = self.env['tier.review'].sudo().search([
                ('model', '=', parent_record._name),
                ('res_id', '=', parent_record.id),
                ('reviewer_id', '=', delegation_user.id),
            ], order='id desc', limit=1)
            if delegated_review:
                delegated_review.delegation_id = applied_delegation.id











    
