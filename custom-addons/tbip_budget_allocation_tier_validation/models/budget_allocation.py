from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree




class BudgetAllocation(models.Model):
    _name = "budget.allocation"
    _inherit = ["budget.allocation", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved"]
    
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','budget_allocation_id',string="History")
    state = fields.Selection(
        selection_add=[('reject', 'Rejected')],
        ondelete={'reject': 'set default'},
    )
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label   = fields.Char(compute="_compute_tier_labels")
    forward_label  = fields.Char(compute="_compute_tier_labels")
    return_label   = fields.Char(compute="_compute_tier_labels")


   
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
    #     """Override to ignore segments for Budget Allocation."""
    #     return True
    
    
    
    
    def action_approve(self):
        Budget = self.env['budget.budget']
    
        segment_fields = [f'segment{i}' for i in range(1, 11)]
    
        for rec in self:
    
            if rec.state == 'approved':
                continue
    
            budget = Budget.search([('fiscal_year_id', '=', rec.fiscal_year_id.id)], limit=1)
    
            if not budget:
                raise ValidationError(
                    "No Budget found for Fiscal Year %s!"
                    % rec.fiscal_year_id.display_name
                )
    
            for alloc_line in rec.allocated_line_ids:
       
                vals = {
                    'budget_id': budget.id,
                    'allocated_line_id': alloc_line.id, 
                    'account_id': alloc_line.with_context(show_parent_account=True).sudo().account_id.id,
                    'account_chapter_id':alloc_line.with_context(show_parent_account=True).sudo().account_id.chapter_group_id.id,
                    'account_sub_chapter_id':alloc_line.with_context(show_parent_account=True).sudo().account_id.account_chapter_id.id,
                    'planned_amount': alloc_line.allocated_budget_amount,
                    'approved_amount': alloc_line.final_distributed_amount,
                    'date_from': alloc_line.start_period,
                    'date_to': alloc_line.end_period,
                }
    
                for field in segment_fields:
                    vals[field] = alloc_line[field].id or False
    
                self.env['budget.lines'].create(vals)
    
            rec.state = 'approved'
    
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved','pending_approval']:
                raise UserError(_("Only Allocations in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True

    def reject_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(lambda x: x.sequence in sequences)
        wizard = self.env.ref(
            "tbip_budget_allocation_tier_validation.view_reject_wizard"
        )
        return {
            "name": self.env._("Reject"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "budget.allocation.reject.wizard",
            "views": [(wizard.id, "form")],
            "view_id": wizard.id,
            "target": "new",
            "context": {
                "default_res_id": self.id,
                "default_res_model": self._name,
                "default_review_ids": reviews.ids,
            },
        }

    @api.model
    def get_view(self, view_id=None, view_type="form", **options):
        res = super().get_view(view_id=view_id, view_type=view_type, **options)
        if view_type == "form":
            doc = etree.XML(res["arch"])
            for name in ("request_validation", "restart_validation"):
                for node in doc.xpath("//button[@name='%s']" % name):
                    cond = node.get("invisible")
                    node.set(
                        "invisible",
                        "(%s) or state == 'reject'" % cond
                        if cond
                        else "state == 'reject'",
                    )
            res["arch"] = etree.tostring(doc)
        return res

    def _get_tier_validation_readonly_domain(self):
        base_domain = super()._get_tier_validation_readonly_domain()
        return "(%s) or state == 'reject'" % base_domain
    
    
    

class BudgetLines(models.Model):
    _inherit = "budget.lines"
    
    
    allocated_line_id = fields.Many2one('allocated.line')
