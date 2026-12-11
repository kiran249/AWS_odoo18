from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree
from markupsafe import Markup



class ProcurementPlan(models.Model):
    _name = "procurement.plan"
    _inherit = ["procurement.plan", "tier.validation"]
    _state_from = ["draft", "pending_approval","approved","hod_approved"]
    # _state_to = ["done"]
    _cancel_state = ()
    
    
    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False
    
    
    
    move_history_ids=fields.One2many('history.move','procurement_plan_id',string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
    is_fiscal_year_budget_approved = fields.Boolean(
    related='fiscal_year.is_budget_approved',
    store=True,
    string='Fiscal Year Budget Approved',)
    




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
                
                
    
    # def action_approve(self):
    #     SubStatus = self.env['sub.status']
    #     Budget = self.env['budget.budget']
    #     BudgetLine = self.env['budget.distribution']
    #
    #     for rec in self:
    #
    #         if rec.sub_status_id and rec.sub_status_id.status_type == 'cancel':
    #             rec.sudo().write({'state': 'cancel'})
    #             return True
    #
    #         if rec.state != 'approved':
    #
    #             budget = Budget.search([
    #                 ('fiscal_year_id', '=', rec.fiscal_year.id),
    #             ], limit=1)
    #             print("-------------------------budget",budget)
    #             if budget:
    #                 print("-------------------------budget.state",budget.state)
    #                 if budget.state == 'draft':
    #                     for line in rec.line_ids:
    #
    #
    #                         account = False
    #                         if line.category == 'consu':
    #                             account = line.categ_id.property_account_expense_categ_id
    #                         else:
    #                             account = line.categ_id.property_account_income_categ_id
    #
    #                         domain = [
    #                             ('budget_id', '=', budget.id),
    #                             ('segment1', '=', line.segment1.id),
    #                             ('segment2', '=', line.segment2.id),
    #                             ('segment3', '=', line.segment3.id),
    #                             ('segment4', '=', line.segment4.id),
    #                             ('segment5', '=', line.segment5.id),
    #                             ('segment6', '=', line.segment6.id),
    #                             ('segment7', '=', line.segment7.id),
    #                             ('segment8', '=', line.segment8.id),
    #                             ('segment9', '=', line.segment9.id),
    #                             ('segment10', '=', line.segment10.id),
    #                             ('account_id', '=', account.id),
    #                         ]
    #
    #                         budget_line = BudgetLine.search(domain, limit=1)
    #
    #                         if not budget_line and budget:
    #
    #                             BudgetLine.create({
    #                                 'budget_id': budget.id,
    #                                 'date_from': budget.date_from,
    #                                 'date_to': budget.date_to,
    #                                 'requested_amount': line.estimated_amounts,
    #                                 'account_id': account.id if account else False,
    #                                 'segment1': line.segment1.id,
    #                                 'segment2': line.segment2.id,
    #                                 'segment3': line.segment3.id,
    #                                 'segment4': line.segment4.id,
    #                                 'segment5': line.segment5.id,
    #                                 'segment6': line.segment6.id,
    #                                 'segment7': line.segment7.id,
    #                                 'segment8': line.segment8.id,
    #                                 'segment9': line.segment9.id,
    #                                 'segment10': line.segment10.id,
    #                                 'procurement_plan_l1_id': line.id,
    #                                 'account_chapter_id': account.chapter_group_id.id,
    #                                 'account_sub_chapter_id': account.account_chapter_id.id
    #                             })
    #             else:
    #                 raise UserError(_("No budget found for the fiscal year of this procurement plan. Please create a budget for the fiscal year before approving the procurement plan."))
    #
    #             active_sub_status = SubStatus.search([
    #                 ('status_type', '=', 'active'),
    #                 ('model_ids.model', '=', rec._name)
    #             ], limit=1)
    #
    #             rec.sudo().write({
    #                 'state': 'approved',
    #                 'sub_status_id': active_sub_status.id if active_sub_status else False
    #             })
    #
    #     return True
    
    def _notify_ordinator_on_reapproval(self):
        self.ensure_one()
        
        # Find the consolidated line linked to this plan
        consolidated_line = self.env['procurement.plan.consolidated.lines'].search([
            ('plan_id', '=', self.id)
        ], limit=1)
        
        if not consolidated_line:
            return
        
        consolidated = consolidated_line.procurement_plan_consolidated_id
        ordinator = consolidated.create_uid
        
        if not ordinator:
            return

        # Create message
        message = self.env['mail.message'].sudo().create({
            'message_type': 'comment',
            'subtype_id': self.env.ref('mail.mt_comment').id,
            'body': Markup(
                "The procurement plan <b>%s</b> has been re-approved and is ready for review.<br/>"
                "Please review the updated values in the consolidated plan <b>%s</b>."
            ) % (self.name, consolidated.name),
            'res_id': consolidated.id,
            'model': consolidated._name,
            'author_id': self.env.user.partner_id.id,
            'partner_ids': [(4, ordinator.partner_id.id)],
        })

        # Push to Discuss inbox
        self.env['mail.notification'].sudo().create({
            'mail_message_id': message.id,
            'res_partner_id': ordinator.partner_id.id,
            'notification_type': 'inbox',
            'notification_status': 'ready',
        })

        # Reset the consolidated line state back to pending
        # consolidated_line.write({'state': 'pending'})

    def _consolidated_total(self):
        # Rejected ad hoc project lines contribute 0 to the consolidated total.
        self.ensure_one()
        return sum(
            line.estimated_amounts
            for line in self.line_ids
            if line.adhoc_project_state != 'rejected'
        )

    def _create_consolidated_line(self, consolidated):
        self.ensure_one()
        total = self._consolidated_total()

        self.env['procurement.plan.consolidated.lines'].create({
            'procurement_plan_consolidated_id': consolidated.id,
            'plan_id': self.id,                    # ← plan.state = 'hod_approved'
            'segment1': self.segment1.id,
            'estimated_amounts': total,
            'sequence': max(consolidated.consolidated_line_ids.mapped('sequence') or [0]) + 1,
            # state is not needed — auto comes from plan_id.state
        })

    def _auto_generate_consolidated_plan(self):
        self.ensure_one()

        if not self.ordinator_id:
            return

        # Find the correct segment1 for the consolidated plan
        segment = self.env['account.analytic.account'].search([
            ('ordinator_id', '=', self.ordinator_id.id),
            ('parent_id', '=', False),  # ← parent_id must be blank
        ], limit=1)

        consolidated = self.env['procurement.plan.consolidated'].search([
            ('ordinator_id', '=', self.ordinator_id.id),
            ('fiscal_year', '=', self.fiscal_year.id),
        ], limit=1)

        if consolidated:
            existing_line = self.env['procurement.plan.consolidated.lines'].search([
                ('plan_id', '=', self.id),
                ('procurement_plan_consolidated_id', '=', consolidated.id),
            ], limit=1)

            if not existing_line:
                self._create_consolidated_line(consolidated)
            else:
                total = self._consolidated_total()
                existing_line.write({'estimated_amounts': total,
                                     'is_updated': True})
            consolidated.write({'has_updated_lines' : True})
            # A new/changed HOD-approved line puts an approved consolidated
            # plan back to Under Review until the Ordonator approves it.
            consolidated._check_all_lines_approved()
        else:
            consolidated = self.env['procurement.plan.consolidated'].create({
                'ordinator_id': self.ordinator_id.id,
                'fiscal_year': self.fiscal_year.id,
                'segment1': segment.id if segment else False,  # ← use the searched segment
                'state': 'draft',
                'name': self.env['ir.sequence'].next_by_code('procurement.plan.consolidated'),
            })
            self._create_consolidated_line(consolidated)

    def _revision_sub_status(self):
        """Edit sub-status for a revision, chosen by budget context:
        'After Budget Approval' once the fiscal year budget is approved,
        'Before Budget Approval' while it is not."""
        self.ensure_one()
        before = not (self.fiscal_year and self.fiscal_year.is_budget_approved)
        return self.env['sub.status'].search([
            ('status_type', '=', 'edit'),
            ('model_ids.model', '=', 'procurement.plan'),
            ('before_budget_approval', '=', before),
        ], limit=1)

    def _check_estimates_within_approved_budget(self):
        """After budget approval, each line's Est. Amount must not exceed its
        Approved Budget (available_budget_amount, fetched per combination)."""
        for rec in self:
            lines = rec.line_ids
            if hasattr(lines, '_fetch_available_budget'):
                lines._fetch_available_budget()
            for line in lines:
                approved = getattr(line, 'available_budget_amount', 0.0) or 0.0
                if approved and line.estimated_amounts > approved:
                    raise UserError(_(
                        "%(line)s: the estimate is %(est)s but the approved "
                        "budget is %(approved)s. This exceeds the approved budget; "
                        "do a Budget Adjustment, then update the plan."
                    ) % {
                        'line': line.procurement_plan_item_id or line.description
                        or _('Line %s') % line.sequence,
                        'est': '{:,.2f}'.format(line.estimated_amounts),
                        'approved': '{:,.2f}'.format(approved),
                    })

    def action_approve(self):
        SubStatus = self.env['sub.status']

        self.ensure_one()

        for rec in self:
            if rec.sub_status_id and rec.sub_status_id.status_type == 'cancel':
                rec.sudo().write({'state': 'cancel'})
                continue

            if rec.state != 'approved':
                active_sub_status = SubStatus.search([
                    ('status_type', '=', 'active'),
                    ('model_ids.model', '=', rec._name)
                ], limit=1)

                # HOD approval always proceeds.
                rec.sudo().write({
                    'state': 'hod_approved',
                    'sub_status_id': active_sub_status.id if active_sub_status else False
                })
                # self._notify_ordinator_on_reapproval()
                rec.line_ids._generate_procurement_plan_item_id()

                # Gate: only push to consolidation once every linked ad hoc
                # project is resolved (approved or rejected). If any is still
                # Draft/Pending, HOD approval stands but consolidation is
                # deferred until the project is resolved.
                pending_lines = rec.line_ids.filtered(
                    lambda l: l.adhoc_project_state in ('draft', 'pending')
                )
                if not pending_lines:
                    self._auto_generate_consolidated_plan()

        return True
    
    def action_ordinator_approve(self):
        self.ensure_one()
        for rec in self:
            rec.sudo().write({
                    'state': 'approved',
                })
            # Submit any ad hoc projects linked to this plan's lines
            adhoc_projects = rec.line_ids.mapped('adhoc_project_id').filtered(
                lambda p: p.state == 'draft'
            )
            for project in adhoc_projects:
                try:
                    project.sudo().request_validation()
                except Exception:
                    pass

            # Find the corresponding consolidated line and approve it
            if 'procurement.plan.consolidated.lines' in self.env:
                consolidated_line = self.env['procurement.plan.consolidated.lines'].search([
                    ('plan_id', '=', rec.id)
                ], limit=1)
                
                if consolidated_line:
                    consolidated_line.write({
                        'reviewed_by': self.env.user.id,
                        'reviewed_date': fields.Datetime.now(),
                        'is_updated': False,  # ← clear highlight once reviewed
                    })
                    # Check if all lines in the consolidated plan are approved
                    consolidated_line._generate_consolidated_line_id()
                    consolidated_line.procurement_plan_consolidated_id._check_all_lines_approved()

        

   

    def action_reset_to_draft(self):
        SubStatus = self.env['sub.status']
    
        for rec in self:
            if rec.state not in ["pending_approval", "approved", "hod_approved"]:
                raise UserError(_("Only entries in 'Approved' or 'Pending Approval' state can be reset to draft."))
    
            new_sub_status = SubStatus.search([
                ('status_type', '=', 'new'),
                ('model_ids.model', '=', rec._name)
            ], limit=1)
    
            rec.sudo().write({
                'state': 'draft',
                'sub_status_id': new_sub_status.id if new_sub_status else False
            })
            if rec.state in ["hod_approved"]:
                if 'procurement.plan.consolidated.lines' in self.env:
                    consolidated_line = self.env['procurement.plan.consolidated.lines'].search([
                        ('plan_id', '=', rec.id)
                    ], limit=1)
                    
                    if consolidated_line:
                        consolidated_line.procurement_plan_consolidated_id._check_all_lines_approved()

    
        return True
    
    
    # ------------------------------------------------------------------
    # Which tier definitions govern a plan
    #
    # A tier set on an organization covers that organization and every unit
    # below it, so one Ordonator tier on the ministry approves the ministry's
    # own plans and its units' plans - the consolidated plan is per ministry.
    # Within a role (HOD / Ordonator) the tier closest to the plan's
    # organization wins: a unit with its own HOD or Ordonator tier keeps it,
    # and the ministry's tier of that role is not added on top.
    #
    # Both checks are defined here on the plan model so the match cannot be
    # replaced by another module's tier.validation override.
    # ------------------------------------------------------------------

    def _plan_tier_role(self, tier):
        ordonator_action = self.env.ref(
            'tbip_procurement_plan_tier_validation.action_procurement_plan_hod_approve',
            raise_if_not_found=False)
        if ordonator_action and tier.server_action_id == ordonator_action:
            return 'ordonator'
        return 'hod'

    def _plan_org_chain(self, account):
        """The organization and its parents, walking parent_id (parent_path
        is not reliably filled on analytic accounts)."""
        chain = self.env['account.analytic.account']
        while account and account not in chain:
            chain |= account
            account = account.parent_id
        return chain

    def _plan_org_depth(self, account):
        return len(self._plan_org_chain(account))

    def _plan_tier_covers(self, tier):
        """Organization (segment1): the plan's or one of its parents.
        Segments 2-10: as before, exact (set on the tier = same on the plan,
        blank on the tier = blank on the plan)."""
        self.ensure_one()
        org, tier_org = self.segment1, tier.segment1
        if not org or not tier_org:
            return not org and not tier_org
        if tier_org not in self._plan_org_chain(org):
            return False
        # The plan header carries segment1 only; segments 2-10 sit on its
        # lines, so a missing field reads as blank.
        for i in range(2, 11):
            tier_val = getattr(tier, f'segment{i}', False)
            plan_val = getattr(self, f'segment{i}', False)
            if (tier_val.id if tier_val else False) != (plan_val.id if plan_val else False):
                return False
        return True

    def _plan_tier_applies(self, tier):
        self.ensure_one()
        if not self._plan_tier_covers(tier):
            return False
        role = self._plan_tier_role(tier)
        candidates = self.env['tier.definition'].search([
            ('model', '=', self._name),
            ('company_id', 'in', [False] + self._get_company().ids),
        ]).filtered(lambda td: self._plan_tier_role(td) == role
                    and self._plan_tier_covers(td))
        closest = max((self._plan_org_depth(td.segment1) for td in candidates), default=0)
        return self._plan_org_depth(tier.segment1) == closest

    def _segments_match(self, tier):
        return self._plan_tier_applies(tier)

    def _tier_definition_segments_exact_equal(self, rec, td):
        if rec._name == self._name:
            return rec._plan_tier_applies(td)
        return super()._tier_definition_segments_exact_equal(rec, td)
    
    

    
    
   
    
    
    