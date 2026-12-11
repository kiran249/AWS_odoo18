from odoo import api, models, fields, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import formatLang
from datetime import datetime, date


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "project.project":
                rec._create_project_project_history_entry(pending_reviews, status="approved")
                # (Removed) Ad-hoc segment6 write-back on approval - the plan now
                # selects an already-approved project directly, so there is
                # nothing to write back.

        return res
    
    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)

        for rec in self:
            if rec._name == "project.project":
                rec._create_project_project_history_entry(pending_reviews, status="rejected")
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

                # A rejected project zeroes its originating plan line's estimate.
                if rec.adhoc_plan_line_id:
                    line = rec.adhoc_plan_line_id
                    line_vals = {'estimated_amounts': 0.0}
                    if 'remaining_balance' in line._fields:
                        line_vals['remaining_balance'] = -(line.po_amount or 0.0)
                    line.sudo().write(line_vals)

                # A rejected ad hoc project counts as resolved: if its plan was
                # HOD-approved and waiting, push it to consolidation now (the
                # rejected line consolidates at 0).
                plan = rec.adhoc_plan_line_id.plan_id if rec.adhoc_plan_line_id else False
                if (
                    plan
                    and plan.state == 'hod_approved'
                    and hasattr(plan, '_auto_generate_consolidated_plan')
                ):
                    still_pending = plan.line_ids.filtered(
                        lambda l: l.adhoc_project_state in ('draft', 'pending')
                    )
                    if not still_pending:
                        plan.sudo()._auto_generate_consolidated_plan()
        return res

    def _create_project_project_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'project_id': rec.id,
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

    def _tier_exception_models(self):
        res = super()._tier_exception_models()
        return res | {'project.project'}

    def request_validation(self):
        # ---------------------------------------------------------
        # Check pending bills/payments before requesting approval
        # when Sub Status is Closed
        # ---------------------------------------------------------
        for rec in self:
            if rec._name != "project.project":
                continue

            if (
                rec.sub_status_id
                and rec.sub_status_id.name == "Closed"
            ):
                rec._check_pending_transactions_before_close()
        res = super().request_validation()

        sub_status_type = False
        for rec in self:
            if rec._name != "project.project":
                continue

            # SCM.P05.3 — opening date in the past is now allowed, so that
            # projects already under way can be registered. Commented out
            # rather than deleted in case the restriction is reinstated.
            # if rec.opening_date and rec.opening_date < fields.Date.today():
            #     raise UserError(_("Opening Date cannot be in the past."))
            # SCM.P05.4 — total cost estimate must be greater than zero
            if not rec.cost_estimate_total or rec.cost_estimate_total <= 0:
                raise UserError(_("Total Cost Estimate must be greater than zero."))

            # Budget availability applies only when a matching approved budget
            # distribution with a positive amount is found. Projects prepared
            # before the budget (no match / zero amount) just proceed.
            budget_line = rec._get_budget_distribution_line()
            if (budget_line and budget_line.approved_budget > 0
                    and rec.cost_estimate_total > budget_line.approved_budget):
                raise UserError(_(
                    "Total Cost Estimate (%s) exceeds the available approved "
                    "budget (%s).") % (
                    rec.cost_estimate_total, budget_line.approved_budget))

            # Funding source split validation - enforced only at approval
            # request (users may type any values during entry). The split must
            # add up to exactly 100%.
            if rec.funding_source_type == 'single':
                # A single source funds the whole project (100%).
                if not rec.funding_agency_id:
                    raise UserError(_(
                        "A Funding Agency is required for a single funding source."))
            elif rec.funding_source_type == 'multiple':
                total_pct = sum(rec.funding_ratio_ids.mapped('percentage'))
                if round(total_pct, 2) != 100.0:
                    raise UserError(_(
                        "Funding source percentages must total 100%% "
                        "(currently %.2f%%).") % total_pct)

            rec.action_check_required_documents()
            rec.validate_documents()
            rec.check_doc_expiry()

            rec._create_project_project_history_entry_request()

            if rec.state not in ("pending_approval", "approved"):
                rec.sudo().write({"state": "pending_approval"})
                rec.action_request_validation(sub_status_type)

        return res

    def _create_project_project_history_entry_request(self):
        """Create project history entry when a project is sent for validation."""
        self.ensure_one()

        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "project_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "project.project":
                rec._create_project_project_history_entry_restart()

                # Block the analytic account — prevent new postings during re-approval
                if rec.account_id:
                    rec.account_id.sudo().write({'block_entries': True})

                model_rec = self.env['ir.model'].search(
                    [('model', '=', self._name)], limit=1
                )

                new_sub_status = False
                if model_rec:
                    new_sub_status = self.env['sub.status'].search([
                        ('status_type', '=', 'edit'),
                        ('model_ids', 'in', [model_rec.id]),
                    ], limit=1)

                if new_sub_status and rec.sub_status_id != new_sub_status:
                    rec.sudo().write({"sub_status_id": new_sub_status.id})

                if not rec.active:
                    rec.sudo().write({'active': True})

                new_sub_status_type = new_sub_status.status_type
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})
                    rec.write({"is_restarted": True})
                    rec.action_request_validation(new_sub_status_type)

        return res

    def _create_project_project_history_entry_restart(self):
        """Create project history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "project_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward """

        res = super()._get_history_relation_field(model)
        if model == 'project.project':
            return 'project_id'

        return res
