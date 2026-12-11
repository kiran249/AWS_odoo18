from markupsafe import Markup

from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree




class AnnualCashPlan(models.Model):
    _name = "annual.cash.plan"
    _inherit = ["annual.cash.plan", "tier.validation"]
    _state_from = ["draft", "pending_approval"]
    
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','annual_cash_plan_id',string="History")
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
        return "%s %s" % (_("Annual"), kind)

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


    # @api.model
    # def generate_monthly_cash_plan(self):
    #     for rec in self:
    #         monthly_plan = super(AnnualCashPlan, self).generate_monthly_cash_plan()
    #         monthly_plan.request_validation()
    #         monthly_plan.validate_tier()
    #     return monthly_plan
    def generate_monthly_cash_plan(self):
        """The Monthly Cash Plan generated from an approved Annual Cash Plan
        is approved by the system (no tier review): the Annual Cash Plan has
        already been through its own approval. Uses the system approval of
        tbip_cash_management, so it works with or without the Monthly Cash
        Plan tier validation installed."""
        return super(
            AnnualCashPlan, self.with_context(approve_generated_mcp=True)
        ).generate_monthly_cash_plan()
    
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

    
    # ─────────────────────────────────────────────
    # Discuss notification to approvers when amounts are edited
    # ─────────────────────────────────────────────
    def _after_line_changes_logged(self, rows):
        """Hook from tbip_cash_management: called after the
        'Cash plan lines modified' note is posted."""
        res = super()._after_line_changes_logged(rows)
        for rec in self:
            rec._notify_approvers_on_edit(rows)
        return res

    def _get_history_approvers(self):
        """All users in this plan's approval history (every row, any status):
        Requested By, To Do By and Done By. The editor is left out."""
        self.ensure_one()
        history = self.sudo().move_history_ids
        users = (
            history.mapped('requested_by')
            | history.mapped('todo_by')
            | history.mapped('done_by')
        )
        return users.filtered(lambda u: u.active and u != self.env.user)

    def _notify_approvers_on_edit(self, rows):
        """Send a Discuss notification (same way as the tier validation
        requester notification) to the approvers in the approval history."""
        self.ensure_one()
        if not rows:
            return
        users = self._get_history_approvers()
        if not users:
            return

        row_tpl = Markup(
            "<tr><td>%s</td><td>%s</td>"
            '<td style="text-align:right">%s</td>'
            '<td style="text-align:right">%s</td></tr>'
        )
        body = Markup(
            "<p>%s</p>"
            '<table class="table table-sm table-bordered">'
            "<thead><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead>"
            "<tbody>%s</tbody></table>"
        ) % (
            _("%(user)s updated amounts on %(record)s.") % {
                'user': self.env.user.name,
                'record': self.display_name,
            },
            _("Account"), _("Month"), _("Old Value"), _("New Value"),
            Markup("").join(row_tpl % tuple(r) for r in rows),
        )

        self.sudo().message_notify(
            partner_ids=users.mapped('partner_id').ids,
            subject=_("Amounts updated on %s") % self.display_name,
            body=body,
            record_name=self.display_name,
            email_layout_xmlid="mail.mail_notification_light",
            model=self._name,
            res_id=self.id,
        )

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
                raise UserError(_("Only Annual Cash Plan in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft', 'is_treasury_verified': False})
        return True