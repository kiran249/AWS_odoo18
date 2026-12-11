# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models,fields,api, _
from odoo.exceptions import UserError


class AccountPayment(models.Model):
    _name = "account.payment"
    _inherit = ["account.payment", "tier.validation"]
    _state_from = ["draft","pending_approval","approved"]
    _state_to = ["in_process", "paid"]
    _cancel_state = "canceled"

    _tier_validation_manual_config = False
    
    
    
    
    # state = fields.Selection(
    #     selection=[
    #         ('draft', "Draft"),
    #         ('pending_approval',"Pending Approval"),
    #         ('approved',"Approved"),
    #         ('in_process', "In Process"),
    #         ('paid', "Paid"),
    #         ('canceled', "Canceled"),
    #         ('rejected', "Rejected"),
    #     ],
    #     required=True,
    #     default='draft',
    #     compute='_compute_state', store=True, readonly=False,
    #     copy=False,
    # )
    
    state = fields.Selection(
    selection_add=[
            ('draft', "Draft"),
            ('pending_approval',"Pending Approval"),
            ('approved',"Approved"),
            ('in_process', "In Process"),
            ('paid', "Paid"),
            ('canceled', "Canceled"),
            ('rejected', "Rejected"),
        ],ondelete={
        'pending_approval': 'set default',
        'approved': 'set default',
        },)
    
    move_history_ids=fields.One2many('history.move','payment_id',string="History")
    show_post_button = fields.Boolean(
        string="Show Post Button",
        compute="_compute_show_post_button",
        store=False
    )
    partner_domain = fields.Char(compute="_compute_partner_domain_html")
    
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
                
    
    # @api.depends('payment_type')
    # def _compute_partner_domain_html(self):
    #     for rec in self:
    #         if rec.payment_type == 'outbound':   
    #             domain = "[('state','=','approved')," \
    #                      "('supplier_rank','>',0)," \
    #                      "('sub_status_id.status_type','=','active')]"
    #
    #         elif rec.payment_type == 'inbound':  
    #             domain = "[('state','=','approved')," \
    #                      "('customer_rank','>',0)," \
    #                      "('sub_status_id.status_type','=','active')]"
    #
    #         else:
    #             domain = "[('state','=','approved')," \
    #                      "('sub_status_id.status_type','=','active')]" 
    #
    #
    #         rec.partner_domain = domain
    
    @api.depends('payment_type')
    def _compute_partner_domain_html(self):
        today = fields.Date.today()
    
        for rec in self:   
            date_domain = (
                f"('valid_from','<=','{today}'),"
                f"('valid_to','>=','{today}'),"
            )
    
            if rec.payment_type == 'outbound':
                domain = "[('state','=','approved')," \
                         "('supplier_rank','>',0)," \
                         "('sub_status_id.status_type','=','active')," \
                         + date_domain + "]"
    
            elif rec.payment_type == 'inbound':
                domain = "[('state','=','approved')," \
                         "('customer_rank','>',0)," \
                         "('sub_status_id.status_type','=','active')," \
                         + date_domain + "]"
    
            else:
                domain = "[('state','=','approved')," \
                         "('sub_status_id.status_type','=','active')," \
                         + date_domain + "]"
    
            rec.partner_domain = domain
    
    
    
    
    
    @api.depends(
        'state',
        'need_validation',
        'validation_status',
        'company_id.enable_approval_workflow'
    )
    def _compute_show_post_button(self):
        for payment in self:
            if payment.company_id.enable_approval_workflow:
                # With approval workflow enabled, show only after approval
                payment.show_post_button = payment.state == 'approved'
            else:
                # Standard behavior
                if payment.need_validation:
                    payment.show_post_button = payment.state == 'approved'
                else:
                    payment.show_post_button = payment.state in ('draft', 'approved')

            if payment.validation_status == 'rejected':
                payment.show_post_button = False
                    
                
    def action_approve(self):
        for rec in self:
            if rec.state != 'pending_approval':
                raise UserError(_("Only entries in 'Pending Approval' state can be approved."))
            rec.sudo().write({'state': 'approved'})
            # if rec.company_id.enable_cash_plan_control:
            #     rec.action_check_cash_plan()
        return True


    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['paid','approved','pending_approval','cancel','in_process']:
                raise UserError(_("Only entries in 'Posted', 'Approved' or 'Pending Approval' ,'In Process' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True
    
    
    def action_post(self):
        approval_enabled = self.env['ir.config_parameter'].sudo().get_param(
            'tbip_base.enable_approval_workflow', 'False'
        ) == 'True'
        # approval_enabled = self.company_id.enable_approval_workflow
        TierDefinition = self.env['tier.definition'].with_context(active_test=True)
    
        if approval_enabled:
            for rec in self:
                if isinstance(rec.id, models.NewId):
                    continue
    
                if rec._context.get('from_payment_wizard') or rec._context.get('active_model') in (
                    'account.move',
                    'account.payment.register'
                ):
                    return super(AccountPayment, self).action_post()
    
                tiers = TierDefinition.search([
                    ('active', '=', True),
                    ('model', '=', rec._name),
                ])
    
                # if not tiers:
                    # raise UserError(_(
                    #     "Approval workflow is enabled, but no matching approval rule is defined for this record. "
                    #     "Posting is blocked until a matching approval rule is available."
                    # ))
    
                matching_tiers = []
                for tier in tiers:
                    if rec._name != 'res.partner' and not rec._segments_match(tier):
                        continue
    
                    if rec.evaluate_tier(tier):
                        matching_tiers.append(tier)
    
                # if tiers and not matching_tiers:
                    # raise UserError(_(
                    #     "Approval workflow is enabled, but no matching approval rule is defined for this record. "
                    #     "Posting is blocked until a matching approval rule is available."
                    # ))
                    
            # if rec.company_id.enable_cash_plan_control:
            #     rec.action_check_cash_plan()
    
        return super(AccountPayment, self.with_context(skip_validation_check=True)).action_post()
    
    
    
    
    
    @api.constrains('state', 'move_id')
    def _check_move_id(self):
        for payment in self:
            if (
                payment.state not in ('draft', 'canceled','pending_approval','approved')
                and not payment.move_id
                and payment.outstanding_account_id
            ):
                raise ValidationError(_("A payment with an outstanding account cannot be confirmed without having a JOURNAL entry."))
            if payment.state == 'draft' and payment.move_id:
                continue


    def action_open_reject_wizard(self):
        self.ensure_one()
        print("=====================================##########################")
        return {
            "name": _("Reject Payment Order"),
            "type": "ir.actions.act_window",
            "res_model": "payment.reject.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_payment_id": self.id},
        }
    
    
