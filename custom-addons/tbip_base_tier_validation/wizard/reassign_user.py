from odoo import models, fields, _
from odoo.exceptions import ValidationError



class ReassignUserWizard(models.TransientModel):
    _name = 'reassign.user.wiz'
    _description = 'Reassign Tier Reviewer'

    old_reviewer_id = fields.Many2one(
        'res.users',
        string='Current Reviewer',
        required=True,
    )

    new_reviewer_id = fields.Many2one(
        'res.users',
        string='Change To Reviewer',
        required=True,
    )

    def action_apply_correction(self):
        self.ensure_one()

        if self.old_reviewer_id == self.new_reviewer_id:
            raise ValidationError(
                _("Current reviewer and new reviewer cannot be the same.")
            )

        TierCorrection = self.env['tier.correction']
        TierCorrectionItem = self.env['tier.correction.item']
        TierReview = self.env['tier.review']
        review_ids = TierReview.browse(self.env.context.get('active_ids', []))
        if not review_ids:
            raise ValidationError(_("No Tier Reviews selected."))

        affected_reviews = review_ids.filtered(
            lambda r: r.status in ('pending', 'waiting')
            and r.reviewer_id == self.old_reviewer_id
        )

        blocked_reviews = TierCorrectionItem.search([
            ('review_ids', 'in', affected_reviews.ids),
            ('correction_id.state', 'not in', ['done','cancel', 'revert']),
        ]).mapped('review_ids')

        if blocked_reviews:
            raise ValidationError(
                _(
                    "Some selected tier reviews are already part of an active correction "
                    "and cannot be corrected again.\n\nBlocked Reviews:\n%s"
                ) % "\n".join(blocked_reviews.mapped('display_name'))
            )

        if not affected_reviews:
            raise ValidationError(
                _("No pending/waiting tier reviews found for selected reviewer.")
            )

        models = set(affected_reviews.mapped('model'))

        model_id = False
        if len(models) == 1:
            model_id = self.env['ir.model']._get(list(models)[0]).id

        correction = TierCorrection.create({
            'name': _('Reviewer Reassignment (%s)') % fields.Datetime.now(),
            'model_id': model_id,
            'correction_type': 'reviewer',
            'old_reviewer_ids': [(6, 0, self.old_reviewer_id.ids)],
            'new_reviewer_ids': [(6, 0, self.new_reviewer_id.ids)],
            'state': 'prepare',
        })

        grouped = {}
        for review in affected_reviews:
            key = (review.model, review.res_id)
            grouped.setdefault(key, self.env['tier.review'])
            grouped[key] |= review

        for (model, res_id), reviews in grouped.items():
            print("-------------------------------model, res_id-",model, res_id)
            if not res_id:
                continue
            TierCorrectionItem.create({
                'correction_id': correction.id,
                'res_model': model,
                'res_id': res_id,
                'resource_ref': f'{model},{res_id}',
                'reference': reviews[0].display_name,
                'new_reviewer_ids': [(6, 0, self.new_reviewer_id.ids)],
                'review_ids': [(6, 0, reviews.ids)],
            })
        

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'tier.correction',
            'res_id': correction.id,
            'view_mode': 'form',
            'target': 'current',
        }
        
        
    
    
