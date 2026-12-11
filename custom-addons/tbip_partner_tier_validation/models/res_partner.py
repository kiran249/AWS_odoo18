# Copyright 2019 Open Source Integrators
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models ,fields,_
from odoo.exceptions import UserError,ValidationError


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "tier.validation"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _state_from = ["draft", "pending_approval","approved"]
    
    _cancel_state = ["inactive"]
    _tier_validation_manual_config = False
    
    
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval','Pending Approval'),
            ('approved','Approved'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        tracking=True,
        default='draft',
    )    
    move_history_ids=fields.One2many('history.move','partner_id',string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    sub_status_id=fields.Many2one('sub.status',string="Sub Status", default=lambda self: self._default_sub_status())
    is_new = fields.Boolean(
        string="Is New", default=True, copy=False,
        help="True until the record is approved for the first time. While True, "
             "a reject/return/reset keeps the Sub Status 'New'; once approved it "
             "is set False so a restart uses the 'Edit' sub-status instead.")
    reset_to_draft_bool=fields.Boolean(string="Reset to Draft",compute="_compute_reset_to_draft_bool")
    vendor_code = fields.Char("Code", readonly=False, copy=False, index=True)
    vendor_customer_label = fields.Char(
        compute="_compute_vendor_customer_label"
    )
    status_type = fields.Selection(related='sub_status_id.status_type',store=False)
    sub_status_domain = fields.Char(compute='_compute_sub_status_domain',store=False)
    deactivation_reason = fields.Text(
        string="Reason", copy=False, tracking=True,
        help="Required when the supplier is set Inactive, Suspended or "
             "Blacklisted; recorded in the chatter.")

    # Sub-status types that count as deactivating a supplier.
    _DEACTIVATION_TYPES = ('inactive', 'suspended', 'blacklisted')

    def write(self, vals):
        before = {rec.id: rec.sub_status_id.status_type for rec in self}
        res = super().write(vals)
        if 'sub_status_id' in vals or 'deactivation_reason' in vals:
            for rec in self:
                st = rec.sub_status_id.status_type
                # Log to the chatter only when the supplier transitions INTO a
                # deactivation status (avoids re-logging on unrelated writes).
                if (st in self._DEACTIVATION_TYPES
                        and before.get(rec.id) != st
                        and rec.deactivation_reason):
                    rec.message_post(body=_(
                        "Supplier set to %s. Reason: %s"
                    ) % (rec.sub_status_id.name or st, rec.deactivation_reason))
        return res

    @api.depends('sub_status_id')
    def _compute_sub_status_domain(self):
        for rec in self:
            base_domain = [('model_ids.model', '=', 'res.partner')]
            if rec.sub_status_id and rec.sub_status_id.status_type == 'new':
                base_domain.append(('status_type', '=', 'new'))
            elif rec.sub_status_id and rec.sub_status_id.status_type != 'new':
                base_domain.append(('status_type', '!=', 'new'))
            rec.sub_status_domain = str(base_domain)
            
    
    @api.onchange('sub_status_id')
    def _onchange_sub_status_id(self):
        if self.sub_status_id:
            current_type = self.sub_status_id.status_type
            # Trigger domain recompute by doing nothing 
            pass
    
        

    @api.model
    def _default_sub_status(self):
        return self.env['sub.status'].search([('status_type', '=', 'new')], limit=1)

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
    
    def _archive_vendor_documents(self):
        for partner in self:
            po_domain = [
                ('partner_id', '=', partner.id),
                ('state', 'in', ['draft', 'pending_approval']),
               
            ]
            move_domain = [
                ('partner_id', '=', partner.id),
                ('state', 'in', ['draft', 'pending_approval']),
                ('move_type', '=', 'in_invoice'),
            ]
            print(po_domain, "PO DOMAIN")
            self.env['purchase.order'].sudo().search(po_domain).write({'x_active': False})
            self.env['account.move'].sudo().search(move_domain).write({'active': False})

          

    def _unarchive_vendor_documents(self):
        for partner in self:
            po_domain = [
                ('partner_id', '=', partner.id),
                ('state', 'in', ['draft', 'pending_approval']),
                ('x_active', '=', False),
            ]
            move_domain = [
                ('partner_id', '=', partner.id),
                ('state', 'in', ['draft', 'pending_approval']),
                ('active', '=', False),
            ]

            self.env['purchase.order'].sudo().with_context(
                active_test=False
            ).search(po_domain).write({'x_active': True})

            self.env['account.move'].sudo().with_context(
                active_test=False
            ).search(move_domain).write({'active': True})

                   
    # def action_approve(self):
    #     partner_model = self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)
    #     user_company = self.env.user.company_id
    #
    #     for rec in self:
    #         sub_status = self.env['sub.status'].search([
    #
    #             ('model_ids', 'in', partner_model.id),
    #             ('status_type', '=', 'active')
    #         ], limit=1)
    #
    #
    #         if not rec.vendor_code:
    #             sequence = None
    #             if rec.customer_rank > 0:
    #                 sequence = user_company.partner_reference_sequence
    #             elif rec.supplier_rank > 0:
    #                 sequence = user_company.vendor_reference_sequence
    #
    #             if sequence:
    #                 rec.vendor_code = sequence.next_by_id()
    #
    #
    #         values = {'state': 'approved'}
    #         if sub_status:
    #             values['sub_status_id'] = sub_status.id    
    #         rec.sudo().write(values)
    #
    #
    #
    #     return True

    def _assign_partner_sequence(self, partner, company):
        if partner.vendor_code:
            return

        sequence = None

        # CUSTOMER
        if partner.customer_rank > 0:
            if partner.company_type == 'company':
                sequence = company.company_customer_sequence
            else:
                sequence = company.individual_customer_sequence

        # VENDOR
        elif partner.supplier_rank > 0:
            if partner.company_type == 'company':
                sequence = company.company_vendor_sequence
            else:
                sequence = company.individual_vendor_sequence

        if sequence:
            partner.vendor_code = sequence.next_by_id()
        
    def action_approve(self):
        partner_model = self.env['ir.model'].search(
            [('model', '=', 'res.partner')],
            limit=1
        )

        user_company = self.env.user.company_id
    
        active_sub_status = self.env['sub.status'].search([
            ('status_type', '=', 'active'),
            ('model_ids', 'in', partner_model.id)
        ], limit=1)
    
        for rec in self:
            if not rec.vendor_code:
                self._assign_partner_sequence(rec, user_company)
            for child in rec.child_ids:
                self._assign_partner_sequence(child, user_company)
            if self._name == 'res.partner':
                if self.sub_status_id.status_type in ('new','edit','active'):
                    if rec.child_ids:
                        # rec.child_ids.write({
                        #     "state": 'approved',
                        #     "sub_status_id": active_sub_status.id if active_sub_status else False,
                        # })
                        for child in rec.child_ids:
                            vals = {
                                "state": "approved",
                            }
                            if child.sub_status_id and child.sub_status_id.status_type in ('new', 'edit', 'active'):
                                if active_sub_status:
                                    vals["sub_status_id"] = active_sub_status.id                   
                            child.sudo().write(vals)
                else:
                    if rec.child_ids:
                        rec.child_ids.write({
                            "state": 'approved',
                            "sub_status_id": self.sub_status_id.id,
                            
                        })
                    status_type = rec.sub_status_id.status_type    
                    if status_type in ('suspended', 'blacklisted'):
                        rec._archive_vendor_documents()

            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
            # First approval: from now on a restart/return uses "Edit", not "New".
            if rec.is_new:
                rec.sudo().write({'is_new': False})
    
           
            if rec.sub_status_id and rec.sub_status_id.status_type in ('new', 'edit', 'active'):
    
                if active_sub_status:
                    rec.sudo().write({
                        'sub_status_id': active_sub_status.id,
                        'active': True
                    })
    
            
            else:
                rec.sudo().write({
                    # 'active': False,
                    'state': 'approved'
                })
    
        return True



    def action_reset_to_draft(self):
        partner_model = self.env['ir.model'].search(
            [('model', '=', 'res.partner')], limit=1
        )  
        for rec in self:
            if rec.state != 'draft':
                sub_status = self.env['sub.status'].search([
                    ('status_type', '=', 'edit'),
                    ('model_ids', 'in', [partner_model.id]),
                ], limit=1)
                
    
                values = {'state': 'draft'}
                if sub_status:
                    values['sub_status_id'] = sub_status.id
                    
    
                rec.sudo().write(values)

    
    
    
    # @api.model
    # def create(self, vals):
    #     partner_model = self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)
    #     sub_status = self.env['sub.status'].search([
    #         ('status_type', '=', 'new'),
    #         ('model_ids', 'in', partner_model.id)
    #     ], limit=1)
    #     if sub_status:
    #         vals['sub_status_id'] = sub_status.id
    #     return super(ResPartner, self).create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        partner_model = self.env['ir.model'].search(
            [('model', '=', 'res.partner')],
            limit=1
        )

        sub_status = self.env['sub.status'].search(
            [
                ('status_type', '=', 'new'),
                ('model_ids', 'in', partner_model.id)
            ],
            limit=1
        )

        if sub_status:
            for vals in vals_list:
                vals['sub_status_id'] = sub_status.id

        return super().create(vals_list)
    
    
    def action_request_update_edit(self):
        partner_model = self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)  
        for rec in self:
            sub_status = self.env['sub.status'].search([
                ('model_ids', 'in', partner_model.id),
                ('status_type', '=', 'edit')
            ], limit=1)
    
            if sub_status:
                rec.sudo().write({
                    'sub_status_id': sub_status.id,
                    # 'reset_to_draft_bool': True,
                })
           
        
        return True

            
    
    def action_set_to_draft(self):
        partner_model = self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)  
        for rec in self:
            sub_status = self.env['sub.status'].search([
                ('status_type', '=', 'new'),
                ('model_ids', 'in', partner_model.id)
            ], limit=1)
    
            values = {'state': 'draft'}
            if sub_status:
                values['sub_status_id'] = sub_status.id
    
            rec.sudo().write(values)     
        return True

            
            
            
    @api.depends('sub_status_id')
    def _compute_reset_to_draft_bool(self):
        partner_model = self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)
        edit_sub_status = self.env['sub.status'].search([
            ('model_ids', 'in', partner_model.id),
            ('status_type', '=', 'edit')
        ], limit=1)

        for rec in self:
            rec.reset_to_draft_bool = bool(
                edit_sub_status and rec.sub_status_id.id == edit_sub_status.id
            )
    
    def _tier_definition_segments_exact_equal(self, record, tier_definition):
        return True
    
    
    @api.depends("customer_rank", "supplier_rank")
    def _compute_vendor_customer_label(self):
        for rec in self:
            cr = rec.customer_rank
            sr = rec.supplier_rank

            if cr > 0 and sr > 0:
                rec.vendor_customer_label = "Customer/Vendor Code"
            elif cr > 0:
                rec.vendor_customer_label = "Customer Code"
            elif sr > 0:
                rec.vendor_customer_label = "Vendor Code"
            else:
                rec.vendor_customer_label = "Vendor Code"
                
                
                
    @api.depends('vendor_code')
    def _compute_display_name(self):
        super()._compute_display_name()  
        for partner in self:
            if partner.vendor_code:
                partner.display_name = f"{partner.display_name} ‒ {partner.vendor_code}"
                
                
                
    def _compute_need_validation(self):
        super()._compute_need_validation()   
        if self._name != 'res.partner':
            return
    
        for rec in self:
            if rec.parent_id or rec.user_ids:
                rec.need_validation = False
                
                
   

    
    
    

   