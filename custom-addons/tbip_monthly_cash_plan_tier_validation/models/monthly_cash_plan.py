# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class MonthlyCashPlan(models.Model):
    _name = "monthly.cash.plan"
    _inherit = ["monthly.cash.plan", "tier.validation"]
    _state_from = ["draft", "pending_approval"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    move_history_ids = fields.One2many(
        "history.move", "monthly_cash_plan_id", string="History"
    )
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    is_treasury_verified = fields.Boolean(string="Is Treasury Verified")

    # ── Maker-checker ─────────────────────────────────────────────────
    # The user who submitted the plan for approval cannot approve it.
    # Only on this model.
    def _maker_checker_kind(self):
        """Plan kind for the message (Expenditure, Revenue or Debt)."""
        self.ensure_one()
        if self.is_debt_plan:
            kind = _("Debt Revenue Plan") if self.plan_type == "revenue" else _("Debt Cash Plan")
        else:
            kind = _("Revenue Forecast") if self.plan_type == "revenue" else _("Cash Plan")
        return "%s %s" % (_("Monthly"), kind)

    def _maker_checker_check(self, reviews=False):
        user = self.env.user
        for rec in self:
            # Maker: the user who submitted the plan for approval (Requested
            # by of its first review). Not the creator: a revision is created
            # by whoever clicks Create Revision, often an approver.
            if rec.review_ids.sorted("id")[:1].requested_by != user:
                continue
            own = (reviews or rec.review_ids).filtered(
                lambda r: r.model == rec._name
                and r.res_id == rec.id
                and r.status in ("waiting", "pending")
                and user in r.reviewer_ids
            )
            if own:
                raise UserError(_(
                    "Maker-Checker Rule: You prepared or submitted %(kind)s "
                    "%(document)s for approval, so you cannot approve it. The "
                    "person who prepares or submits a document cannot also "
                    "act as its approver.",
                    kind=rec._maker_checker_kind(),
                    document=rec.name or rec.display_name,
                ))

    def validate_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        self._maker_checker_check(self.review_ids.filtered(
            lambda r: r.sequence in sequences or r.approve_sequence_bypass))
        return super().validate_tier()
    
    def action_verify(self):
        for rec in self:
            if rec.state == 'approved':
                tier_reviews = rec.review_ids
                user_reviews = tier_reviews.filtered(
                    lambda r: r.status == "pending" and (self.env.user in r.reviewer_ids)
                )
                user_reviews.write(
                    {
                        "status": "approved",
                        "done_by": self.env.user.id,
                        "reviewed_date": fields.Datetime.now(),
                    }
                )
                rec.is_treasury_verified = True

    def _compute_tier_labels(self):
        user = self.env.user
        for record in self:
            reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
            tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id
            if tier_def:
                record.validate_label = tier_def.validate_button_label or "Validate"
                record.reject_label = tier_def.reject_button_label or "Reject"
                record.forward_label = tier_def.forward_button_label or "Forward"
                record.return_label = tier_def.return_button_label or "Return"
            else:
                record.validate_label = "Validate"
                record.reject_label = "Reject"
                record.forward_label = "Forward"
                record.return_label = "Return"

    def _compute_hide_reviews(self):
        """No approval banner, Change Reviewer or Restart Approval on an
        approved plan, even if a review was left on it."""
        for rec in self:
            rec.hide_reviews = rec.state == "approved" or rec.state not in self._state_from

    def _approve_system_generated(self, message):
        """Approved by the system (no tier review): note it in the Approval
        History and refresh the reviewers' to-do counters."""
        had_open_reviews = bool(self.sudo().review_ids.filtered(
            lambda r: r.status in ("waiting", "pending")))
        res = super()._approve_system_generated(message)
        for rec in self:
            rec._create_monthly_cash_plan_history_entry_system()
        if had_open_reviews:
            self._update_counter({"review_deleted": True})
        return res

    def _create_monthly_cash_plan_history_entry_system(self):
        """Approval History line of a plan the system approved."""
        self.ensure_one()
        next_sequence = max(self.move_history_ids.mapped("sequence") or [0]) + 1
        self.env["history.move"].sudo().create({
            "monthly_cash_plan_id": self.id,
            "sequence": next_sequence,
            "description": _("Approved by the system"),
            "status": "approved",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _segments_match(self, tier):
        """Override to ignore segments."""
        return True

    def action_approve(self):
        for rec in self:
            if rec.state != "approved":
                rec._compute_quarter_balance()
                rec.sudo().write({"state": "approved"})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ["approved", "pending_approval"]:
                raise UserError(
                    _("Only Monthly Cash Plan in 'Approved' or 'Pending Approval' state can be reset to draft.")
                )
            rec.sudo().write({"state": "draft"})
        return True
