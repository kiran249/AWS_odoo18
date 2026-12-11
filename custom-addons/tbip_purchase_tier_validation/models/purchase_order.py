# Copyright 2017 ForgeFlow S.L.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models,fields,api,_
import json
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval
import traceback, logging
_logger = logging.getLogger(__name__)
CLOSURE_REQUESTS = ('request_cancel', 'request_terminate')
CLOSURE_ACTIONS = {
    'request_cancel': 'cancel',
    'request_terminate': 'terminate',
}
CLOSURE_RESTORE_STATE = 'purchase'


class PurchaseOrder(models.Model):
    _name = "purchase.order"
    _inherit = ["purchase.order", "tier.validation"]
    _state_from = ["draft","sent","to approve","pending_approval","approved"]
    _state_to = ["purchase"]

    _tier_validation_manual_config = False
    
    
    move_history_ids=fields.One2many('history.move','purchase_id',string="History")
    partner_domain = fields.Char(compute="_compute_partner_domain_html")

    # ── Tier definition matching ────────────────────────────────────────
    # Same rule as vendor bills: a segment left blank on the definition
    # means "any", and of the definitions that fit only those naming the
    # most segments are used. The strict rule this replaces also demanded
    # the contract be blank wherever the definition was, so a contract
    # carrying a Fund (segment 2) matched no Organisation-only definition and
    # Request Approval never showed.

    def _tier_definition_segments_fit(self, tier):
        """Every segment the definition names equals the contract's."""
        self.ensure_one()
        for i in range(1, 11):
            tier_value = getattr(tier, f"segment{i}", False)
            if not tier_value:
                continue
            value = getattr(self, f"segment{i}", False)
            if not value or value.id != tier_value.id:
                return False
        return True

    def _tier_definition_is_applicable(self, tier):
        """Mirrors the definition_domain test of _compute_need_validation, so
        specificity is only ranked among definitions that compete for this
        contract."""
        self.ensure_one()
        if not tier.definition_domain:
            return True
        try:
            domain = safe_eval(tier.definition_domain)
        except Exception:
            return True
        if not isinstance(self.id, int):
            return True
        return bool(self.search_count([("id", "=", self.id)] + domain))

    @staticmethod
    def _tier_definition_segment_score(tier):
        return sum(1 for i in range(1, 11) if getattr(tier, f"segment{i}", False))

    def _segments_match(self, tier):
        # Gate on need_validation: only "does it fit" matters here.
        return self._tier_definition_segments_fit(tier)

    def _tier_definition_segments_exact_equal(self, rec, td):
        if not rec._tier_definition_segments_fit(td):
            return False
        candidates = self.env['tier.definition'].search([
            ('model', '=', rec._name),
            ('company_id', 'in', [False] + rec._get_company().ids),
        ]).filtered(lambda c: rec._tier_definition_is_applicable(c))
        best = max(
            (self._tier_definition_segment_score(c) for c in candidates
             if rec._tier_definition_segments_fit(c)),
            default=0,
        )
        return self._tier_definition_segment_score(td) == best
    
    
    
    # state = fields.Selection([
    #     ('draft', 'RFQ'),
    #     ('pending_approval', 'Pending Approval'),
    #     ('approved', 'Approved'),
    #     ('sent', 'RFQ Sent'),
    #     ('to approve', 'To Approve'),
    #     ('purchase', 'Purchase Order'),
    #     ('done', 'Locked'),
    #     ('cancel', 'Cancelled')
    # ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)
    
    state = fields.Selection(
    selection_add=[
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('sent', 'RFQ Sent'),
        ('to approve', 'To Approve'),
        ('purchase', 'Purchase Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled'),
        ('terminate', 'Terminated')
        ])
    

    
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    show_confirm_button = fields.Boolean(compute='_compute_show_confirm_button',store=False)


    @api.depends('state', 'need_validation', 'sub_status_id', 'sub_status_id.status_type')
    def _compute_show_confirm_button(self):
        for order in self:
            if order.sub_status_id.status_type == 'cancel':
                order.show_confirm_button = False
            elif order.need_validation:
                order.show_confirm_button = order.state == 'approved'
            else:
                order.show_confirm_button = order.state in ('draft', 'approved')
    
    
    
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
    
    
    
    
    def action_approve(self):
        for rec in self:
            is_cancel_request = (
                rec.sub_status_id
                and rec.sub_status_id.status_type == 'pending'
            )
            if is_cancel_request:
                sub_status = self.env["sub.status"].search(
                    [
                        ("model_ids.model", "=", "purchase.order"),
                        ("status_type", "=", "cancel"),
                    ],
                    limit=1,
                )
                if sub_status:
                    rec.sudo().write({'sub_status_id':sub_status.id})
                rec.sudo().write({'state': 'approved'})
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True
   
    
    # def _restore_after_closure_rejected(self):
    #     """A rejected cancel/terminate request leaves the contract as it was: Purchase Order / Active."""
    #     self.ensure_one()
        # active_sub_status = self.env['sub.status'].search([
        #     ('model_ids.model', '=', 'purchase.order'),
        #     ('status_type', '=', 'active'),
        # ], limit=1)
        # if not active_sub_status:
        #     raise ValidationError(
        #         _("Sub status '%s' is not configured for Purchase Orders.") % 'Active')
        # print(active_sub_status, "activeSUBSTATUS")
        # self.sudo().write({
        #     'sub_status_id': active_sub_status.id,
        # })
    #     self.validate_tier()
    #     self.message_post(body=_(
    #         "The %s request was rejected. The contract is back to Purchase Order / Active.",
    #         self.sub_status_id.name or "closure",
    #     ))

    # def button_draft(self):
    #     """A rejected cancel/terminate request returns the contract to Purchase Order / Active.

    #     The tier definition's Post Reject Action calls button_draft(), so the closure case
    #     is handled here instead of sending the contract to Draft.
    #     """
    #     self.ensure_one()
    #     if self.sub_status_type in CLOSURE_REQUESTS:
    #         print("ENTER")
          
    #         raise ValidationError("!@#$%^*%")
    #     return super().button_draft()
    def action_post_reject(self):
        """Post Reject Action: closure requests return to Active, anything else goes to Draft."""
        self.ensure_one()
        if self.sub_status_type in CLOSURE_REQUESTS:
            return self._restore_after_closure_rejected()
        return self.button_draft()

    def _restore_after_closure_rejected(self):
        self.ensure_one()
        active_sub_status = self.env['sub.status'].search([
            ('model_ids.model', '=', 'purchase.order'),
            ('status_type', '=', 'active'),
        ], limit=1)
        if not active_sub_status:
            raise ValidationError(_("Sub status 'Active' is not configured for Purchase Orders."))

        # one write: state and sub status together, so the PO never sits in
        # 'purchase' with a request sub status (that would make need_validation true again)
        self.sudo().with_context(skip_closure_reject=True).write({
            'state': 'purchase',
            'sub_status_id': active_sub_status.id,
        })
        return True

    @api.depends('company_id')
    def _compute_partner_domain_html(self):
        today = fields.Date.today()   
        for rec in self:
            domain = (
                "[('supplier_rank','>',0),"
                "('state','=','approved'),"
                "('sub_status_id.status_type','=','active'),"
                "('valid_from','<=','%s'),"
                "('valid_to','>=','%s'),"
                "'|',('parent_id','=',False),('is_company','=',True)"
                "]"
            ) % (today, today)
    
            rec.partner_domain = domain
    
    
    
    
    
