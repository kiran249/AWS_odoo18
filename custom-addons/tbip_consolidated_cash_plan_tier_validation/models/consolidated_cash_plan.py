from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree




class ConsolidatedCashPlan(models.Model):
    _name = "consolidated.cash.plan"
    _inherit = ["consolidated.cash.plan", "tier.validation"]
    _state_from = ["draft", "pending_approval"]
    
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','consolidated_cash_plan_id',string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    is_treasury_verified = fields.Boolean(string="Is Treasury Verified")

    # ── Maker-checker ─────────────────────────────────────────────────
    # The user who submitted the plan for approval cannot approve it.
    # Only on this model.
    def _maker_checker_kind(self):
        """Plan kind for the message (Expenditure or Revenue)."""
        self.ensure_one()
        if self.plan_type == "revenue":
            return _("Consolidated Revenue Forecast")
        return _("Consolidated Cash Plan")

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

    
    def _segments_match(self, tier):
        """Override to ignore segments for budgets."""
        return True
    
    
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


    
    def action_approve(self):
        for rec in self:
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved','pending_approval']:
                raise UserError(_("Only Consolidated Cash Plan in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft', 'is_treasury_verified': False})
        return True
    
    
    




        
        