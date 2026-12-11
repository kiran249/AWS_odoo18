from odoo import api, models, fields, _
from odoo.exceptions import UserError


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        valid_user_reviews = reviews.filtered(
            lambda r: r.status == "pending" and self.env.user in r.reviewer_ids
        )
        if not valid_user_reviews:
            return False

        pending_review_ids = valid_user_reviews.ids
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name != "procurement.plan":
                continue
            approved_now = self.env['tier.review'].browse(pending_review_ids).filtered(
                lambda r: r.status == "approved"
            )
            if approved_now:
                rec._create_procurement_history_entry(approved_now, status="approved")
        return res

    def validate_tier(self,has_comment=False):
        self.ensure_one()
        if has_comment:
            self.has_comment = False
        if (
            self._name == "procurement.plan"
            and self.sub_status_id
            and self.sub_status_id.status_type == "cancel"
            and self.sub_status_id.has_comment
        ):
            return {
                'type': 'ir.actions.act_window',
                'name': _('Cancellation Warning'),
                'res_model': 'cancel.reason.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_res_model': self._name,
                    'default_res_id': self.id,
                    'default_message': self.sub_status_id.message,
                }
            }
        return super().validate_tier()

    def _rejected_tier(self, reviews):
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "procurement.plan":
                rec._create_procurement_history_entry(reviews, status="rejected")
                model_rec = self.env['ir.model'].search(
                    [('model', '=', rec._name)], limit=1
                )
                if model_rec:
                    suspended_status = self.env['sub.status'].search([
                        ('status_type', '=', 'suspended'),
                        ('model_ids', 'in', [model_rec.id]),
                    ], limit=1)
                    if suspended_status:
                        rec.sudo().write({'sub_status_id': suspended_status.id})
        return res

    def _create_procurement_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1
            for review in reviews:
                rec.move_history_ids.create({
                    'procurement_plan_id': rec.id,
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
        res = super().request_validation()
        today = fields.Date.today()
        for rec in self:
            if rec._name == "procurement.plan":
                rec._check_line_amounts_positive()
                rec._check_details_within_line_estimates()
                date_from = rec.planning_calendar_id.date_from
                date_to = rec.planning_calendar_id.date_to
                budget_approved = bool(
                    rec.fiscal_year and rec.fiscal_year.is_budget_approved)
                if not budget_approved:
                    if not (date_from and date_to and date_from <= today <= date_to):
                        raise UserError(
                            _("You can only request validation within the Planning Calendar "
                              "period (%(date_from)s to %(date_to)s).",
                              date_from=date_from, date_to=date_to)
                        )
                else:
                    # After budget approval (a revision): line estimates must not
                    # exceed the approved budget.
                    rec._check_estimates_within_approved_budget()
                # A revision carries a budget-context sub-status: Before Budget
                # Approval while the budget is not approved, After Budget Approval
                # once it is.
                if getattr(rec, 'x_revision_number', 0):
                    sub = rec._revision_sub_status()
                    if sub:
                        rec.sudo().write({'sub_status_id': sub.id})
                    rec._log_revision_line_changes()
                rec.action_check_required_documents()
                rec.validate_documents()
                rec.check_doc_expiry()
                rec._create_procurement_history_entry_request()
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
        return res

    def _create_procurement_history_entry_request(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "procurement_plan_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def restart_validation(self):
        res = super().restart_validation()
        SubStatus = self.env['sub.status']

        for rec in self:
            if rec._name == "procurement.plan":
                rec._create_procurement_history_entry_restart()

                # Use the "After Budget Approval" edit sub-status once the budget
                # is approved, otherwise "Before Budget Approval". The estimate vs
                # approved budget check runs on Request Approval, not here, so a
                # plan that is over budget can still be opened to correct it.
                new_sub_status = rec._revision_sub_status()

                vals = {}
                if rec.state != "draft":
                    vals['state'] = 'draft'
                vals['sub_status_id'] = new_sub_status.id if new_sub_status else False

                if vals:
                    rec.sudo().write(vals)

                # Restarting pulls the plan out of consolidation: remove its
                # consolidated line so a draft plan no longer shows there. It is
                # re-created automatically when the plan is HOD-approved again.
                consolidated_lines = self.env['procurement.plan.consolidated.lines'].sudo().search([
                    ('plan_id', '=', rec.id)
                ])
                if consolidated_lines:
                    consolidated_lines.unlink()

        return res

    def _create_procurement_history_entry_restart(self):
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1
        self.move_history_ids.create({
            "procurement_plan_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _notify_accepted_reviews_body(self):
        self.ensure_one()
        if self._name == "procurement.plan":
            if self.sub_status_id and self.sub_status_id.status_type == "cancel":
                return _("A cancellation review has been accepted.")
        return super()._notify_accepted_reviews_body()

    def _notify_created_review_body(self):
        self.ensure_one()
        if self._name == "procurement.plan":
            if self.sub_status_id and self.sub_status_id.status_type == "cancel":
                return _(
                    "A cancellation review has been created by %s.",
                    self.env.user.name,
                )
        return super()._notify_created_review_body()

    def _notify_requested_review_body(self):
        self.ensure_one()
        if self._name == "procurement.plan":
            if self.sub_status_id and self.sub_status_id.status_type == "cancel":
                return _(
                    "A cancellation review has been requested by %s.",
                    self.env.user.name,
                )
        return super()._notify_requested_review_body()

    def _tier_definition_segments_exact_equal(self, rec, td):
        for i in range(1, 11):
            seg_field = f"segment{i}"
            td_val = getattr(td, seg_field, False)
            rec_val = getattr(rec, seg_field, False)

            if not td_val and not rec_val:
                continue

            if td_val and rec_val:
                if td_val.id == rec_val.id:
                    continue
                if rec._name == "procurement.plan":
                    if rec_val.id in rec_val.search([('id', 'child_of', td_val.id)]).ids:
                        continue

            return False

        return True
