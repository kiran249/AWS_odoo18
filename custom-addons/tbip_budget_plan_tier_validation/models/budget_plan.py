from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree


class BudgetPlan(models.Model):
    _name = "budget.plan"
    _inherit = ["budget.plan", "tier.validation","statusbar.time.mixin"]
    _state_from = ["draft", "pending", "approved"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    move_history_ids = fields.One2many('history.move', 'budget_plan_id', string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
    ], 'Status', default='draft', index=True, copy=False, tracking=True)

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

    # def _segments_match(self, tier):
    #     """Override to ignore segments for budget plan."""
    #     return True

    def action_approve(self):
        for rec in self:
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved', 'pending']:
                raise UserError(
                    _("Only entries in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True







