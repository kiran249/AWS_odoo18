from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree




class BudgetPlanning(models.Model):
    _name = "budget.planning"
    _inherit = ["budget.planning", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved"]
    
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','budget_planning_id',string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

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
    #     """Override to ignore segments for budgets."""
    #     return True
    
    
    def action_approve(self):
        for rec in self:
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved','pending_approval']:
                raise UserError(_("Only Budgets in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True
    
    def action_validate_totals(self):
        for rec in self:
            year = rec.fiscal_year_id.date_from.year if rec.fiscal_year_id.date_from else False

            groups = [
                (_('Projected Receipts'), ('income', 'income_fy_plus_1', 'income_fy_plus_2')),
                (_('Expenditure'), ('expense', 'expense_fy_plus_1', 'expense_fy_plus_2')),
            ]
            if rec.budget_category == 'general_budget':
                groups += [
                    (_('Debt Receipt Total'), ('debt', 'debt_fy_plus_1', 'debt_fy_plus_2')),
                    (_('Debt Payment Total'), ('debt_payment', 'debt_payment_fy_plus_1', 'debt_payment_fy_plus_2')),
                ]

            errors = []
            for label, field_names in groups:
                for offset, fname in enumerate(field_names):
                    if rec[fname] <= 0:
                        period = year + offset if year else 'FY+%s' % offset
                        errors.append(_("%(label)s (%(period)s)", label=label, period=period))

            if errors:
                raise ValidationError(
                    _("The following amounts must be greater than 0:\n%s", "\n".join("- " + e for e in errors))
                )      
            