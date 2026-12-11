from odoo import models, fields, api, _
from lxml import etree
from odoo.exceptions import UserError, ValidationError

class ProjectProject(models.Model):
    _name = "project.project"
    _inherit = ["project.project", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved"]

    # Only the visible status bar: another view adds an invisible 'state' to
    # the header too, and the buttons were inserted after both (shown twice).
    _tier_validation_buttons_xpath = "/form/header/field[@name='state'][@widget='statusbar']"
    _tier_validation_manual_config = False
    _state_to = ["approved"]

    move_history_ids = fields.One2many('history.move', 'project_id', string="History")
    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

    # Final approver (PID) may correct the cost while reviewing: Total Cost
    # Estimate and the Year-Wise Cost Breakdown stay editable for the user whose
    # pending review is the last step; every other field stays locked.
    COST_EDITABLE_ON_FINAL_REVIEW = ('cost_estimate_total', 'year_breakdown_ids')

    can_edit_cost_on_review = fields.Boolean(
        compute='_compute_can_edit_cost_on_review')

    @api.depends_context('uid')
    def _compute_can_edit_cost_on_review(self):
        user = self.env.user
        for rec in self:
            reviews = rec.review_ids
            last_seq = max(reviews.mapped('sequence') or [0])
            rec.can_edit_cost_on_review = any(
                r.status == 'pending' and r.sequence == last_seq
                and user in r.reviewer_ids
                for r in reviews)

    def _year_breakdown_errors(self):
        """Year-Wise Cost Breakdown rules of a multi-year project: each fiscal
        year once, and the years add up to the Total Cost Estimate."""
        self.ensure_one()
        if self.type_of_project != 'multi_year' or not self.year_breakdown_ids:
            return []
        errors = []
        seen = set()
        for line in self.year_breakdown_ids:
            fy = line.fiscal_year_id
            if fy and fy.id in seen:
                errors.append(_(
                    "Fiscal year %(year)s is entered more than once in the "
                    "Year-Wise Cost Breakdown.", year=fy.display_name))
            seen.add(fy.id)
        year_total = sum(self.year_breakdown_ids.mapped('amount'))
        estimate = self.cost_estimate_total or 0.0
        currency = self.currency_id or self.env.company.currency_id
        if currency.compare_amounts(year_total, estimate) != 0:
            errors.append(_(
                "Year-Wise Cost Breakdown total (%(total)s) must equal the Total "
                "Cost Estimate (%(estimate)s).",
                total='{:,.2f}'.format(year_total),
                estimate='{:,.2f}'.format(estimate)))
        return errors

    @api.constrains('type_of_project', 'cost_estimate_total', 'year_breakdown_ids')
    def _check_year_breakdown_matches_cost(self):
        # On every save: draft, PID editing the cost while reviewing, revisions.
        for rec in self:
            errors = rec._year_breakdown_errors()
            if errors:
                raise ValidationError("\n".join(errors))

    def _validate_tier(self, tiers=False):
        # Approving also checks it: covers projects saved before the rule.
        for rec in self:
            errors = rec._year_breakdown_errors()
            if errors:
                raise UserError(_(
                    "Cannot approve %(project)s:\n\n%(errors)s",
                    project=rec.display_name, errors="\n".join(errors)))
        return super()._validate_tier(tiers)

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        res = super().get_view(view_id=view_id, view_type=view_type, **options)
        if view_type != 'form':
            return res
        doc = etree.XML(res['arch'])
        changed = False
        for name in self.COST_EDITABLE_ON_FINAL_REVIEW:
            for node in doc.xpath("//field[@name='%s'][not(ancestor::field)]" % name):
                ro = node.attrib.get('readonly')
                if ro and 'can_edit_cost_on_review' not in ro:
                    node.attrib['readonly'] = '(%s) and not can_edit_cost_on_review' % ro
                    changed = True
        if changed:
            res['arch'] = etree.tostring(doc)
        return res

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
        """Other segments are ignored; the Organisation is checked in
        evaluate_tier()."""
        return True

    def _project_tier_org(self):
        """Organisation whose project tier definitions govern this project:
        its own Organisation, or the nearest parent that has project tier
        definitions (e.g. Home Affairs -> Luangprabang Province). Empty when
        none in the chain has any."""
        self.ensure_one()
        org_ids = set(self.env['tier.definition'].search([
            ('model', '=', 'project.project'),
            ('segment1', '!=', False),
        ]).mapped('segment1').ids)
        org = self.department_id
        while org:
            if org.id in org_ids:
                return org
            org = org.parent_id
        return self.env['account.analytic.account']

    def evaluate_tier(self, tier):
        # project.project is a tier exception model, so every project tier
        # definition is considered for every project. Keep only the ones of
        # the project's Organisation (or nearest parent with definitions);
        # definitions without an Organisation still apply to all.
        if self._name == 'project.project' and tier.segment1:
            for rec in self:
                if tier.segment1 != rec._project_tier_org():
                    return self.browse()
        return super().evaluate_tier(tier)

    def _get_project_sub_status(self, status_type):
        model = self.env['ir.model']._get('project.project')
        return self.env['sub.status'].search([
            ('status_type', '=', status_type),
            ('model_ids', '=', model.id),
        ], limit=1)

    # Sub statuses that deactivate a project on approval: the project is
    # archived and its analytic account blocked against further entries. Listed
    # explicitly so a sub status added later never archives by falling through.
    _DEACTIVATING_SUB_STATUSES = ('inactive', 'suspended', 'blacklisted')

    def action_approve(self):
        plan = self.env.company.project_analytic_plan_id
        if not plan:
            raise UserError(_(
                "Cannot approve — the Project analytic segment plan is not configured.\n"
                "Go to Settings → Capital Projects and set the Project Analytic Plan."
            ))

        active_status = self._get_project_sub_status('active')

        for rec in self:
            if rec.state == 'approved':
                continue

            company = rec.company_id or self.env.company
            existing_code = rec.project_code

            sub_status_type = rec.sub_status_id.status_type

            if existing_code:
                rec.sudo().write({'state': 'approved'})
            else:
                rec.sudo().write({'state': 'approved'})
                rec.action_request_validation(sub_status_type)

            new_code = rec.project_code

            # Handle analytic account
            analytic = rec.account_id
            if analytic:
                analytic.sudo().write({
                    'name': rec.name,
                    'code': new_code,
                    'block_entries': False,
                })
            else:
                analytic = self.env['account.analytic.account'].sudo().create({
                    'name': rec.name,
                    'code': new_code,
                    'plan_id': plan.id,
                    'company_id': company.id,
                })
                rec.sudo().write({'account_id': analytic.id})

            # Now that the analytic account exists, refresh the project's Budget
            # Combinations so the Project (Segment 6) column is filled in. The
            # write-triggered rebuild only fires when account_id is in vals, which
            # is not the case when the analytic already existed.
            if analytic and hasattr(rec, '_rebuild_budget_combinations'):
                rec.with_context(
                    _skip_combo_rebuild=True)._rebuild_budget_combinations()

            # (Removed) Ad-hoc write-back of segment6/estimate to the originating
            # plan line on approval - the plan now selects an already-approved
            # project directly (Project field), so no write-back is needed.

            project_model = self.env['ir.model'].search([
                ('model', '=', 'project.project')
            ], limit=1)

            allowed_sub_status = self.env['sub.status'].search([
                '|', '|',
                ('status_type', '=', 'new'),
                ('status_type', '=', 'edit'),
                ('status_type', '=', 'active'),
                ('model_ids', 'in', project_model.id)
            ])

            active_sub_status = self.env['sub.status'].search([
                ('status_type', '=', 'active'),
                ('model_ids', 'in', project_model.id)
            ], limit=1)

            status_type = rec.sub_status_id.status_type

            if status_type in ('new', 'edit', 'active'):
                rec.sudo().write({'sub_status_id': active_sub_status.id})

            elif status_type in self._DEACTIVATING_SUB_STATUSES:
                rec.sudo().write({'active': False})
                analytic = rec.account_id
                if analytic:
                    analytic.sudo().write({
                        'name': rec.name,
                        'code': new_code,
                        'block_entries': True,
                    })

            # Anything else is left alone: the project stays live and keeps the
            # sub status it was approved with. Closed lands here - it finalises
            # a project rather than deactivating it.

        return True

    def _ensure_adhoc_writeback(self):
        """Write the project's analytic account into the originating procurement
        plan line's segment6 (plus the fiscal-year estimate) and push the plan
        to consolidation once all its ad hoc projects are resolved. Works on
        every approval path (action_approve button OR tier Validate)."""
        for rec in self:
            if rec._name != 'project.project' or not rec.adhoc_plan_line_id:
                continue
            analytic = rec.account_id
            if not analytic:
                plan = self.env.company.project_analytic_plan_id
                if plan and rec.project_code:
                    analytic = self.env['account.analytic.account'].sudo().create({
                        'name': rec.name,
                        'code': rec.project_code,
                        'plan_id': plan.id,
                        'company_id': (rec.company_id or self.env.company).id,
                    })
                    rec.sudo().write({'account_id': analytic.id})
            if not analytic:
                continue
            # Refresh the project's Budget Combinations so the Project (Segment 6)
            # column reflects the analytic account before it is pulled onto lines.
            if hasattr(rec, '_rebuild_budget_combinations'):
                rec.with_context(
                    _skip_combo_rebuild=True)._rebuild_budget_combinations()
            line = rec.adhoc_plan_line_id
            est = line._get_project_estimate(rec)
            line_vals = {'segment6': analytic.id, 'estimated_amounts': est}
            if 'remaining_balance' in line._fields:
                line_vals['remaining_balance'] = est - (line.po_amount or 0.0)
            line.sudo().write(line_vals)
            plan_rec = line.plan_id
            if (
                plan_rec
                and plan_rec.state == 'hod_approved'
                and hasattr(plan_rec, '_auto_generate_consolidated_plan')
            ):
                still_pending = plan_rec.line_ids.filtered(
                    lambda l: l.adhoc_project_state in ('draft', 'pending')
                )
                if not still_pending:
                    plan_rec.sudo()._auto_generate_consolidated_plan()


    # def action_approve(self):
    #     for rec in self:
    #         if rec.state != 'approved':
    #             #status & substatus updation
    #             project_model = self.env['ir.model'].search([
    #                 ('model', '=', 'project.project')
    #             ], limit=1)
    #
    #             allowed_sub_status = self.env['sub.status'].search([
    #                 '|', '|',
    #                 ('status_type', '=', 'new'),
    #                 ('status_type', '=', 'edit'),
    #                 ('status_type', '=', 'active'),
    #                 ('model_ids', 'in', project_model.id)
    #             ])
    #
    #             active_sub_status = self.env['sub.status'].search([
    #                 ('status_type', '=', 'active'),
    #                 ('model_ids', 'in', project_model.id)
    #             ], limit=1)
    #
    #             sub_status_type = rec.sub_status_id.status_type
    #
    #             rec.sudo().write({'state': 'approved', 'project_code': False})
    #             rec.action_request_validation(sub_status_type)  # regenerates project_code for approved state
    #
    #             if rec.sub_status_id.status_type in ('new', 'edit', 'active'):
    #                 rec.sudo().write({'sub_status_id': active_sub_status.id})
    #
    #             elif rec.sub_status_id.status_type == 'active':
    #                 pass
    #
    #             else:
    #                 rec.sudo().write({'active': False})
    #
    #             # Create analytic account under the configured Project plan
    #             plan = self.env.company.project_analytic_plan_id
    #             company = rec.company_id or self.env.company
    #             existing = self.env['account.analytic.account'].sudo().search(
    #                 [('code', '=', rec.project_code)], limit=1
    #             ) if rec.project_code else self.env['account.analytic.account']
    #             if plan and not existing:
    #                 analytic = self.env['account.analytic.account'].sudo().create({
    #                     'name': rec.name,
    #                     'code': rec.project_code,
    #                     'plan_id': plan.id,
    #                     'company_id': company.id,
    #                 })
                    # Link to the project's account_id so we can find it on reset
        #             rec.sudo().write({'account_id': analytic.id})
        # return True



    # def restart_validation(self):
    #     edit_status = self._get_project_sub_status('edit')

    #     for rec in self:
    #         # Block the analytic account — prevent new postings during re-approval
    #         if rec.account_id:
    #             rec.account_id.sudo().write({'block_entries': True})
    #         if edit_status:
    #             rec.sudo().write({'sub_status_id': edit_status.id})

    #     return super().restart_validation()

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved', 'pending_approval']:
                raise UserError(_("Only Projects in 'Approved' or 'Pending Approval' state can be reset to draft."))
            rec.sudo().write({'state': 'draft'})
        return True

    # ─────────────────────────────────────────────────────────────────────────
    # SCM.P05 — Pre-submission validations (run when requesting tier approval)
    # ─────────────────────────────────────────────────────────────────────────

    def _validate_ifmis_project(self):
        """
        Runs all SCM.P05 business rules before the tier validation request
        is sent. Raises UserError with a consolidated list of all failures
        so the user can fix everything at once.
        """
        self.ensure_one()
        errors = []

        # ── Group 1: Mandatory fields ─────────────────────────────────────────
        if not self.name:
            errors.append(_("• Project Name is required."))
        # Procurement Title is no longer mandatory (per requirement).
        # if not self.project_title:
        #     errors.append(_("• Procurement Title is required."))
        if not self.project_description:
            errors.append(_("• Project Description is required."))
        # Implementing Agency is no longer mandatory (per requirement).
        # if not self.implementing_agency_id:
        #     errors.append(_("• Implementing Agency is required."))
        if not self.funding_source_type:
            errors.append(_("• Funding Source Type is required."))
        if self.funding_source_type == 'single' and not self.funding_agency_id:
            errors.append(_("• Funding Agency is required."))
        if not self.type_of_project:
            errors.append(_("• Type of Project (In-Year / Multi-Year) is required."))
        if not self.opening_date:
            errors.append(_("• Opening Date is required."))
        if not self.closing_date:
            errors.append(_("• Closing Date is required."))
        # if not self.non_duplicity_acknowledged:
        #     errors.append(_("• Non-Duplicity Certificate must be acknowledged before submission."))
        if not self.project_category_id:
            errors.append(_("• Project Category is required."))
        if not self.project_nature_id:
            errors.append(_("• Project Nature is required."))
        if not self.project_type_output_id:
            errors.append(_("• Project Type Output is required."))
        if not self.project_sub_type_id:
            errors.append(_("• Project Sub-Type is required."))
        # Sub-Plan Classification is no longer mandatory (per requirement).
        # if not self.sub_plan_classification:
        #     errors.append(_("• Sub-Plan Classification is required."))
        # Procurement Classification is no longer mandatory (per requirement).
        # if not self.procurement_classification:
        #     errors.append(_("• Procurement Classification is required."))
        # Procurement Item Classification is no longer mandatory (per requirement).
        # if not self.procurement_item_classification:
        #     errors.append(_("• Procurement Item Classification is required."))
        # Beneficiaries: a single location keeps them on the project; with
        # several locations each location row carries its own.
        if self.geo_location_type == 'multiple':
            missing = self.geo_allocation_ids.filtered(lambda a: not a.beneficiary_ids)
            if not self.geo_allocation_ids:
                errors.append(_("• At least one Location must be added."))
            elif missing:
                errors.append(_(
                    "• Select at least one Beneficiary on each location. Missing on: %s.",
                    ", ".join(missing.mapped(lambda a: a.location_id.display_name or _("(no location)")))))
        elif not self.beneficiary_ids:
            errors.append(_("• At least one Project Beneficiary must be selected."))
        if not self.cost_estimate_total:
            errors.append(_("• Total Cost Estimate is required."))
        # Budget Code is no longer mandatory (per requirement).
        # if not self.budget_code_id:
        #     errors.append(_("• Budget Code is required."))
        # procurement_plan_id is optional — no mandatory validation
        if not self.admin_approval_number:
            errors.append(_("• Administrative Approval Number is required."))
        # if not self.province_id:
        #     errors.append(_("• Province (Physical Location) is required."))
        # if not self.district_id:
        #     errors.append(_("• District (Physical Location) is required."))
        if not self.department_id:
            errors.append(_("• Organization is required."))
        if not self.fiscal_year_id:
            errors.append(_("• Fiscal Year is required."))

        # ── Group 2: Date constraints ─────────────────────────────────────────
        if self.opening_date and self.closing_date:
            if self.closing_date <= self.opening_date:
                errors.append(_("• Closing Date must be after Opening Date."))
        # opening date in past is allowed — no restriction

        # ── Group 3: Financial constraints ────────────────────────────────────
        if self.cost_estimate_total and self.cost_estimate_total <= 0:
            errors.append(_("• Total Cost Estimate must be greater than zero."))

        if self.type_of_project == 'in_year':
            if not self.financial_approval_inyear:
                errors.append(_("• Financial Approval Amount (Current Year) is required for In-Year projects."))
            elif self.financial_approval_inyear > self.cost_estimate_total:
                errors.append(_("• Financial Approval Amount cannot exceed the Total Cost Estimate."))

        if self.type_of_project == 'multi_year':
            if not self.year_breakdown_ids:
                errors.append(_("• Year-Wise Cost Breakdown is required for Multi-Year projects."))
            else:
                errors.extend("• " + e for e in self._year_breakdown_errors())
                # All fiscal years within the project period must have a breakdown line
                if self.opening_date and self.closing_date:
                    required_fys = self.env['account.fiscal.year'].search([
                        ('date_from', '<=', self.closing_date),
                        ('date_to',   '>=', self.opening_date),
                    ])
                    covered_fy_ids = self.year_breakdown_ids.mapped('fiscal_year_id').ids
                    missing_fys = required_fys.filtered(lambda fy: fy.id not in covered_fy_ids)
                    if missing_fys:
                        missing_names = ', '.join(missing_fys.mapped('name'))
                        errors.append(_(
                            "• Year-Wise Cost Breakdown must cover all fiscal years within the project period. "
                            "Missing: %(years)s.",
                            years=missing_names
                        ))
            if not self.first_year_amount:
                errors.append(_("• First-Year Financial Approval Amount is required for Multi-Year projects."))
            elif self.first_year_amount > self.cost_estimate_total:
                errors.append(_("• First-Year Amount cannot exceed the Total Cost Estimate."))
            if not self.milestone_ids:
                errors.append(_("• At least one Project Milestone is required for Multi-Year projects."))
            else:
                for m in self.milestone_ids:
                    if self.opening_date and self.closing_date and m.deadline:
                        if not (self.opening_date <= m.deadline <= self.closing_date):
                            errors.append(_(
                                "• Milestone '%(name)s' deadline must fall between Opening Date and Closing Date.",
                                name=m.name
                            ))
                milestone_total = sum(self.milestone_ids.mapped('payment_amount'))
                if round(milestone_total, 2) > round(self.cost_estimate_total, 2):
                    errors.append(_(
                        "• Project Milestones total (%(total)s) cannot exceed the Total Cost Estimate (%(estimate)s).",
                        total=milestone_total, estimate=self.cost_estimate_total
                    ))

        # ── Group 4: Funding ratio constraint ─────────────────────────────────
        if self.funding_source_type == 'multiple':
            if len(self.funding_ratio_ids) < 2:
                errors.append(_("• Multiple Sources funding requires at least two funding agency entries."))
            else:
                ratio_total = sum(self.funding_ratio_ids.mapped('percentage'))
                if round(ratio_total, 2) != 100.0:
                    errors.append(_(
                        "• Funding ratios must sum to 100%% (currently %(total)s%%).",
                        total=ratio_total
                    ))
                if not all(line.funding_agency_id for line in self.funding_ratio_ids):
                    errors.append(_("• All funding ratio lines must have a Funding Agency selected."))

        # ── Group 5: Reference existence checks ───────────────────────────────
        # if self.procurement_plan_id and self.procurement_plan_id.state != 'approved':
        #     errors.append(_("• The linked Procurement Plan must be in Approved status."))

        # ── Group 6: Program linkage ───────────────────────────────────────────
        if self.is_part_of_program and not self.program_id:
            errors.append(_("• Program Code / ID is required when the project is part of a program."))


        # ── Group 8: Analytic plan integrity (uses configured plans from Settings) ──
        company = self.env.company
        org_plan = company.project_org_plan_id
        geo_plan = company.project_geo_plan_id
        fund_plan = company.project_funding_plan_id
        prog_plan = company.project_programme_plan_id

        if org_plan:
            if self.department_id and self.department_id.plan_id != org_plan:
                errors.append(_("• Department must be selected from the Organisation analytic plan."))
            if self.implementing_agency_id and self.implementing_agency_id.plan_id != org_plan:
                errors.append(_("• Implementing Agency must be selected from the Organisation analytic plan."))
        if fund_plan:
            if self.funding_agency_id and self.funding_agency_id.plan_id != fund_plan:
                errors.append(_("• Funding Agency must be selected from the Source of Fund analytic plan."))
        if geo_plan:
            if self.province_id and self.province_id.plan_id != geo_plan:
                errors.append(_("• Province must be selected from the Geo-Location analytic plan."))
            if self.district_id and self.district_id.plan_id != geo_plan:
                errors.append(_("• District must be selected from the Geo-Location analytic plan."))
            if self.village_id and self.village_id.plan_id != geo_plan:
                errors.append(_("• Village must be selected from the Geo-Location analytic plan."))
        if prog_plan:
            if self.program_id and self.program_id.plan_id != prog_plan:
                errors.append(_("• Program must be selected from the Programme analytic plan."))

        # ── Raise all errors at once ───────────────────────────────────────────
        if errors:
            raise UserError(
                _("Please fix the following issues before submitting for approval:\n\n%s") %
                "\n".join(errors)
            )

    def request_validation(self):
        for rec in self:
            rec._validate_ifmis_project()
        return super().request_validation()
