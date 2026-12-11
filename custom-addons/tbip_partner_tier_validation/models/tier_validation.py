from odoo import api, models, fields,_
from odoo.exceptions import ValidationError

class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"



    # def _validate_tier(self,reviews):
    #     res = super()._validate_tier(reviews)
    #     for rec in self:
    #         if rec._name == "res.partner":
    #             rec._create_partner_history_entry(reviews,status="approved")
    #     return res
    #
    # def _rejected_tier(self,reviews):
    #     res = super()._rejected_tier(reviews)
    #     for rec in self:
    #         if rec._name == "res.partner":
    #             rec._create_partner_history_entry(reviews,status="rejected")
    #     return res

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "res.partner":
                self._check_required_fields()
                self.action_check_required_documents()
                self.validate_documents()
                self.check_doc_expiry()
                rec._create_partner_history_entry(pending_reviews,status="approved")

        return res

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        new_sub_status = self.env['sub.status'].search([
            ('status_type', '=', 'new'),
            ('model_ids.model', '=', 'res.partner'),
        ], limit=1)
        edit_sub_status = self.env['sub.status'].search([
            ('status_type', '=', 'edit'),
            ('model_ids.model', '=', 'res.partner'),
        ], limit=1)
        for rec in self:
            if rec._name == "res.partner":
                rec._create_partner_history_entry(pending_reviews, status="rejected")
                # Never-approved -> stays "New"; already-approved -> "Edit".
                target = new_sub_status if rec.is_new else edit_sub_status
                if target:
                    rec.sudo().write({'sub_status_id': target.id})

        return res

    def _create_partner_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'partner_id': rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': status,
                    'todo_by': review.reviewer_id.id,
                    'done_by': rec.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': review.comment or '',
                })
                next_sequence += 1


    def request_validation(self):

    # First, calculate the major-change flag.
        for rec in self:
            if rec._name == "res.partner":
                is_changed = rec._has_major_changes()

                rec.sudo().with_context(
                    skip_major_change_detection=True
                ).write({
                    'major_change_pending': is_changed,
                })

        # The Tier Validation framework now sees the updated Boolean.
        res = super().request_validation()

        for rec in self:
            if rec._name == "res.partner":
                self._check_vendor_bank_account()
                self._check_required_fields()
                self.action_check_required_documents()
                self.validate_documents()
                self.check_doc_expiry()

                rec._create_partner_history_entry_request()

                if rec.state not in ("pending_approval", "approve"):
                    rec.sudo().write({"state": "pending_approval"})

        return res

    def _create_partner_history_entry_request(self):
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "partner_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })






    def restart_validation(self):
        # Capture the original status before generic restart changes it.
        approved_major_change_ids = self.filtered(
            lambda rec: (
                rec._name == 'res.partner'
                and rec.state == 'approved'
                and rec.major_change_pending
            )
        ).ids
        pending_major_change_ids = self.filtered(
            lambda rec: (
                rec._name == 'res.partner'
                and rec.state == 'pending_approval'
                and rec.major_change_pending
            )
        ).ids
        res = super().restart_validation()

        partner_model = self.env['ir.model'].search(
            [('model', '=', 'res.partner')],
            limit=1
        )

        edit_status = self.env['sub.status'].search([
            ('status_type', '=', 'edit'),
            ('model_ids', 'in', [partner_model.id]),
        ], limit=1)

        new_status = self.env['sub.status'].search([
            ('status_type', '=', 'new'),
            ('model_ids', 'in', [partner_model.id]),
        ], limit=1)

        for rec in self:
            if rec._name == "res.partner":
                rec._unarchive_vendor_documents()
                rec._create_partner_history_entry_restart()
                rec.review_ids = rec.review_ids.filtered(lambda r: r.id)

                values = {}

                if rec.state != "draft":
                    values["state"] = "draft"

                sub_status = new_status if rec.is_new else edit_status

                if sub_status:
                    values["sub_status_id"] = sub_status.id

                    if sub_status.status_type in ('new', 'edit', 'active'):
                        values["active"] = True

                if values:
                    rec.sudo().write(values)

                if rec.child_ids:
                    rec.child_ids.sudo().write({
                        "tier_validation_locked": False,
                    })

                    if sub_status:
                        valid_children = rec.child_ids.filtered(
                            lambda c: c.sub_status_id
                            and c.sub_status_id.status_type in ('new', 'edit', 'active')
                        )

                        if valid_children:
                            valid_children.sudo().write({
                                "state": "draft",
                                "sub_status_id": sub_status.id,
                            })

                # Reset only when restarting an already-approved vendor.
                if rec.id in approved_major_change_ids:
                    rec.sudo().with_context(
                        skip_major_change_detection=True
                    ).write({
                        'major_change_pending': False,
                    })

                # A pending approval restart must retain the flag.
                elif rec.id in pending_major_change_ids:
                    rec.sudo().with_context(
                        skip_major_change_detection=True
                    ).write({
                        'major_change_pending': True,
                    })
        return res



    def _create_partner_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "partner_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })



    # def _forward_tier(self, reviews):
    #     to_be_forwarded = reviews.filtered(
    #         lambda r: r.status == "pending"
    #         and self.env.user in r.reviewer_ids
    #     )
    #     res = super()._forward_tier(reviews)
    #     for rec in self:
    #         if rec._name == "res.partner" and to_be_forwarded:
    #             rec._create_forward_history_entry_partner(to_be_forwarded)
    #     return res
    #
    #
    # def _create_forward_history_entry_partner(self, reviews):
    #     ForwardWizard = self.env['tier.validation.forward.wizard']
    #     for rec in self:
    #         existing_sequences = rec.move_history_ids.mapped("sequence")
    #         next_sequence = max(existing_sequences or [0]) + 1
    #
    #
    #         forward_wizard = ForwardWizard.search(
    #             [('res_id', '=', rec.id), ('res_model', '=', rec._name)],
    #             order='id desc',
    #             limit=1
    #         )
    #
    #         forward_user = forward_wizard.forward_reviewer_id.id if forward_wizard else False
    #         # forward_comment = forward_wizard.forward_description or ''
    #         status = ('escalated' if self.env.context.get('is_escalation') else 'forwarded')
    #
    #         for review in reviews:
    #             rec.move_history_ids.create({
    #                 'partner_id': rec.id,
    #                 'sequence': next_sequence,
    #                 'requested_by': review.requested_by.id,
    #                 'description': review.definition_id.name,
    #                 'status': status,
    #                 'todo_by': forward_user,
    #                 'done_by': rec.env.user.id,
    #                 'validation_date': fields.Datetime.now(),
    #                 'comment': review.comment,
    #             })
    #             next_sequence += 1
