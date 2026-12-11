from odoo import models,fields,api,_
from odoo.exceptions import UserError,ValidationError
from lxml import etree
import json
from markupsafe import Markup

# Unit Submission Status: row status -> counter group shown on the tab.
UNIT_STATUS_GROUPS = {
    'approved': ('approved',),
    'submitted': ('submitted', 'awaiting_adhoc'),
    'in_progress': ('draft', 'pending_hod'),
    'not_started': ('not_started', 'pending'),
}
UNIT_STATUS_LABELS = {
    'approved': 'Approved',
    'submitted': 'Submitted',
    'in_progress': 'In Progress',
    'not_started': 'Not Started',
}


class ProcurementPlanConsolidated(models.Model):
    _name = "procurement.plan.consolidated"
    _description = "Procurement Plan Consolidated"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, 
                       index=True, default=lambda self: 'New')

    department_id = fields.Many2one("hr.department", string="Department")
    fiscal_year = fields.Many2one("account.fiscal.year",string="Fiscal Year",domain=[("state", "=", "open")], tracking=True)
    currency_id = fields.Many2one("res.currency", string="Currency", required=True,
                    default=lambda self: self.env.company.currency_id.id)
    ordinator_id = fields.Many2one("res.users", string="Ordinator")
    line_ids = fields.One2many("procurement.plan.consol.line", "plan_consol_id", string="Plan Lines")
    child_apps = fields.Many2many(
        'procurement.plan',
        'procurement_plan_child_rel',
        'plan_consol_id',
        'child_plan_id',    
        string='Child APPs',
        domain="[('state', '=', 'approved')]",
        help="Select departmental plans that are approved."
    )
    amount_total = fields.Monetary(
        string="Total Value", currency_field="currency_id",
        compute="_compute_amount_total", store=True, tracking=True
    )

    version= fields.Float(string="Version", default=1.0 ,tracking=True)
    load_visibility = fields.Boolean(string="Load Visibility", default=False)
    
    segment1 = fields.Many2one('account.analytic.account')
    
    consolidated_line_ids=fields.One2many('procurement.plan.consolidated.lines','procurement_plan_consolidated_id',string="Consolidated Lines")

    state = fields.Selection([
        ('draft',       'Draft'),
        ('in_review',   'Under Review'),
        ('approved',    'Approved'),
    ], default='draft')

    has_updated_lines = fields.Boolean(
        string='Has Updated Lines',
        default=False,
        store=True
    )

    is_in_review = fields.Boolean('Is Reviewed', default=False)
    can_load_lines = fields.Boolean(
        compute='_compute_can_load_lines',
        string='Can Load Lines',
    )

    total_estimated_amounts = fields.Monetary(
        string='Total Estimated Amount',
        compute='_compute_total_estimated_amounts',
        currency_field='currency_id',
        store=True,
    )

    has_hod_approved_lines = fields.Boolean(
    compute='_compute_has_hod_approved_lines',
    string='Has HOD Approved Lines'
    )

    is_current_user_ordinator = fields.Boolean(
    compute='_compute_is_current_user_ordinator',
    string='Is Current User Ordinator',
    )

    # ── Unit submission completeness (SCM.P01.7) ─────────────────────────────
    unit_status_ids = fields.One2many(
        'procurement.plan.unit.status', 'consolidated_id',
        string='Unit Submissions')
    unit_coverage = fields.Char(
        compute='_compute_unit_coverage', string='Unit Coverage')
    unit_count_approved = fields.Integer(compute='_compute_unit_coverage')
    unit_count_submitted = fields.Integer(compute='_compute_unit_coverage')
    unit_count_in_progress = fields.Integer(compute='_compute_unit_coverage')
    unit_count_not_started = fields.Integer(compute='_compute_unit_coverage')
    unit_progress = fields.Float(compute='_compute_unit_coverage', string='Submitted %')
    

    tier_level_label = fields.Char(
    string='Consolidation Level',
    compute='_compute_tier_level_label',
    store=True,)

    @api.depends('name')
    def _compute_tier_level_label(self):
        for rec in self:
            rec.tier_level_label = 'Tier 1 level consolidation'

    @api.depends('ordinator_id')
    def _compute_is_current_user_ordinator(self):
        for rec in self:
            rec.is_current_user_ordinator = (
                rec.ordinator_id and rec.ordinator_id == self.env.user
            )

    @api.depends('unit_status_ids.status')
    def _compute_unit_coverage(self):
        for rec in self:
            counts = rec._unit_status_counts()
            rec.unit_count_approved = counts['approved']
            rec.unit_count_submitted = counts['submitted']
            rec.unit_count_in_progress = counts['in_progress']
            rec.unit_count_not_started = counts['not_started']
            total = len(rec.unit_status_ids)
            done = counts['approved'] + counts['submitted']
            rec.unit_progress = (100.0 * done / total) if total else 0.0
            rec.unit_coverage = _(
                "%(done)s of %(total)s units submitted",
                done=counts['approved'] + counts['submitted'],
                total=len(rec.unit_status_ids),
            )

    def _unit_status_counts(self):
        self.ensure_one()
        counts = dict.fromkeys(UNIT_STATUS_GROUPS, 0)
        for row in self.unit_status_ids:
            for group, statuses in UNIT_STATUS_GROUPS.items():
                if row.status in statuses:
                    counts[group] += 1
        return counts

    def _expected_units(self):
        """All Tier 1 + Tier 2 organizations under this ordinator."""
        self.ensure_one()
        if not self.ordinator_id:
            return self.env['account.analytic.account']
        return self.env['account.analytic.account'].search([
            ('ordinator_id', '=', self.ordinator_id.id),
        ])

    def _populate_unit_status(self):
        """Bring the unit rows up to date. Rows are updated in place (not
        rebuilt) so the reminder history on each unit is kept."""
        # sudo: the status must not depend on which plans the viewer can read.
        Plan = self.env['procurement.plan'].sudo()
        Row = self.env['procurement.plan.unit.status'].sudo()
        for rec in self:
            if not rec.fiscal_year:
                rec.unit_status_ids.sudo().unlink()
                continue
            existing, duplicates = {}, Row
            for r in rec.unit_status_ids.sudo():
                if r.unit_id.id in existing:
                    duplicates |= r
                else:
                    existing[r.unit_id.id] = r
            duplicates.unlink()
            seen = set()
            for unit in rec._expected_units():
                # newest plan of the unit for the year, ignoring cancelled ones
                plan = Plan.search([
                    ('segment1', '=', unit.id),
                    ('fiscal_year', '=', rec.fiscal_year.id),
                    ('state', '!=', 'cancel'),
                ], order='id desc', limit=1)
                vals = {
                    'unit_id': unit.id,
                    'unit_code': unit.code,
                    'unit_name': rec._unit_short_name(unit),
                    'plan_id': plan.id,
                    'status': rec._unit_plan_status(plan),
                    'line_count': len(plan.line_ids),
                    'estimated_amounts': sum(plan.line_ids.mapped('estimated_amounts')),
                }
                row = existing.get(unit.id)
                if row:
                    changed = {k: v for k, v in vals.items()
                               if (row[k].id if k in ('unit_id', 'plan_id') else row[k]) != v}
                    if changed:
                        row.write(changed)
                else:
                    Row.create(dict(vals, consolidated_id=rec.id))
                seen.add(unit.id)
            stale = [r for uid, r in existing.items() if uid not in seen]
            if stale:
                Row.browse([r.id for r in stale]).unlink()

    def _unit_short_name(self, unit):
        """Path without the ministry (the plan is already for that ministry)."""
        path = (unit.complete_name if 'complete_name' in unit._fields else '') or unit.name or ''
        parts = [p.strip() for p in path.split('/')]
        if len(parts) > 1:
            parts = parts[1:]
        return ' / '.join(parts)

    @staticmethod
    def _unit_plan_status(plan):
        if not plan:
            return 'not_started'
        if plan.state == 'approved':
            return 'approved'
        if plan.state == 'hod_approved':
            return 'awaiting_adhoc' if getattr(plan, 'awaiting_adhoc_approval', False) else 'submitted'
        if plan.state == 'pending_approval':
            return 'pending_hod'
        return 'draft'

    def _action_open_unit_status(self, group=None):
        """Counters on the Unit Submission Status tab: refresh, then list the units."""
        self.ensure_one()
        self._populate_unit_status()
        domain = [('consolidated_id', '=', self.id)]
        name = _('Units - %s', self.name)
        if group:
            domain.append(('status', 'in', UNIT_STATUS_GROUPS[group]))
            name = _('%(label)s Units - %(plan)s', label=UNIT_STATUS_LABELS[group], plan=self.name)
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'procurement.plan.unit.status',
            'view_mode': 'list',
            'views': [(self.env.ref('tbip_ifmis_procurement.view_procurement_plan_unit_status_list').id, 'list')],
            'search_view_id': [self.env.ref('tbip_ifmis_procurement.view_procurement_plan_unit_status_search').id],
            'domain': domain,
            'limit': 50,
            'target': 'current',
            'context': {'create': False, 'edit': False, 'delete': False},
        }

    def action_units_all(self):
        return self._action_open_unit_status()

    def action_units_approved(self):
        return self._action_open_unit_status('approved')

    def action_units_submitted(self):
        return self._action_open_unit_status('submitted')

    def action_units_in_progress(self):
        return self._action_open_unit_status('in_progress')

    def action_units_not_started(self):
        return self._action_open_unit_status('not_started')

    def action_refresh_unit_status(self):
        self._populate_unit_status()
        return True

    @api.depends('consolidated_line_ids.state')
    def _compute_has_hod_approved_lines(self):
        for rec in self:
            rec.has_hod_approved_lines = any(
                line.state == 'hod_approved' for line in rec.consolidated_line_ids
            )

    def action_dismiss_banner(self):
        self.ensure_one()
        self.has_updated_lines = False
        # Clear the per-line highlight too
        self.consolidated_line_ids.write({'is_updated': False})
        return {
            'type': 'ir.actions.client',
            'tag': 'soft_reload',
        }

    @api.depends('consolidated_line_ids.estimated_amounts')
    def _compute_total_estimated_amounts(self):
        for rec in self:
            rec.total_estimated_amounts = sum(
                rec.consolidated_line_ids.mapped('estimated_amounts')
            )

    @api.depends('state')
    def _compute_can_load_lines(self):
        today = fields.Date.today()
        calendar = self.env['planning.calendar'].search([
            ('state', '=', 'open')
        ], limit=1)

        # Pre-calculate result — handles empty calendar too
        result = bool(calendar and today > calendar.date_to)

        for rec in self:
            rec.can_load_lines = result and rec.state == 'draft' # ← always assigns, True or False

    # @api.depends('consolidated_line_ids.state')
    # def _compute_has_updated_lines(self):
    #     for rec in self:
    #         rec.has_updated_lines = any(
    #             line.state == 'pending_approval' 
    #             for line in rec.consolidated_line_ids 
    #             if line.was_returned  # only lines that were previously returned
    #         )
    
    def _check_all_lines_approved(self):
        """Called after every line update."""
        for rec in self:
            states = rec.consolidated_line_ids.mapped('state')
            if not states:
                rec.write({'state' : 'draft'})
            elif all(s == 'approved' for s in states):
                rec.write({'state' : 'approved',
                           'has_updated_lines':False})
            elif any(s == 'hod_approved' for s in states):
                rec.write({'state': 'in_review'})
            else:
                rec.write({'state': 'draft'})

    def action_refresh_lines(self):
        self.ensure_one()
        # self.load_consolidated_lines()  # syncs latest values
        self._check_all_lines_approved()
        self._populate_unit_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'soft_reload',
        }
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        form_meta = res['views'].get('form')
        if not form_meta:
            return res

        arch_str = form_meta.get('arch')
        if not arch_str:
            return res

        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res

        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        for node in arch.xpath("//field[@name='segment1']"):

            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', 'segment1')],
                limit=1
            )
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")

                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}

                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or "Segment")

            # allowed_values = getattr(
            #     user,
            #     'allowed_segment1_ids',
            #     self.env['account.analytic.account']
            # )
            # allowed_ids = allowed_values.ids
            #
            # if allowed_ids:
            #     node.set(
            #         "domain",
            #         f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]"
            #     )
            # else:
            #     node.set(
            #         "domain",
            #         f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
            #     )

        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res


    def unlink(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(
                _("You do not have the rights to delete Consolidated procurement plans. Only Administrators can delete.")
            )
        return super(ProcurementPlanConsolidated, self).unlink()

    def write(self, vals):
        if any(field in vals for field in ['fiscal_year', 'department_id', 'child_apps']):
            vals['load_visibility'] = False
            vals['line_ids'] = [(5, 0, 0)]
        res = super().write(vals)
        if any(f in vals for f in ('fiscal_year', 'ordinator_id', 'segment1')):
            self._populate_unit_status()
        return res

    @api.depends(
        'line_ids.mon1', 'line_ids.mon2', 'line_ids.mon3', 'line_ids.mon4',
        'line_ids.mon5', 'line_ids.mon6', 'line_ids.mon7', 'line_ids.mon8',
        'line_ids.mon9', 'line_ids.mon10', 'line_ids.mon11', 'line_ids.mon12',
        'line_ids.price_unit'
    )
    def _compute_amount_total(self):
        for rec in self:
            total = 0.0
            for line in rec.line_ids:
                quantity = (
                    (line.mon1 or 0.0) + (line.mon2 or 0.0) + (line.mon3 or 0.0) +
                    (line.mon4 or 0.0) + (line.mon5 or 0.0) + (line.mon6 or 0.0) +
                    (line.mon7 or 0.0) + (line.mon8 or 0.0) + (line.mon9 or 0.0) +
                    (line.mon10 or 0.0) + (line.mon11 or 0.0) + (line.mon12 or 0.0)
                )
                subtotal = quantity * (line.price_unit or 0.0)
                total += subtotal
            rec.amount_total = total

            

    @api.onchange('fiscal_year', 'department_id')
    def _onchange_fiscal_year_department(self):
        if self.fiscal_year:
            domain = [
                ('state', '=', 'approved'),
                ('fiscal_year', '=', self.fiscal_year.id)
            ]
            if self.department_id:
                domain += ['|',
                        ('department_id', '=', self.department_id.id),
                        ('department_id.parent_id', '=', self.department_id.id)]
            child_plans = self.env['procurement.plan'].search(domain)
            self.child_apps = [(6, 0, child_plans.ids)]
            
    def action_generate_consolidated_lines(self):
        if not self.child_apps:
            raise UserError(_("Please select at least one departmental APP to consolidate from."))
        self.line_ids.unlink()

        aggregated = {}

        for child in self.child_apps:
            for line in child.line_ids:
                key = (
                    line.product_id.id,
                    line.category if line.category else False,
                    line.uom_id.id if line.uom_id else False,
                )
                if key not in aggregated:
                    aggregated[key] = {
                        'vals': {
                            'plan_consol_id': self.id,
                            'product_id': line.product_id.id,
                            'description': line.description,
                            'category': line.category,
                            'categ_id': line.categ_id.id if line.categ_id else False,
                            'uom_id': line.uom_id.id if line.uom_id else False,
                            'price_unit': line.product_id.standard_price if line.product_id else 0.0,
                            'mon1': 0.0,
                            'mon2': 0.0,
                            'mon3': 0.0,
                            'mon4': 0.0,
                            'mon5': 0.0,
                            'mon6': 0.0,
                            'mon7': 0.0,
                            'mon8': 0.0,
                            'mon9': 0.0,
                            'mon10': 0.0,
                            'mon11': 0.0,
                            'mon12': 0.0,
                        },
                        'source_lines': self.env['procurement.plan.line']
                    }

                aggregated[key]['vals']['mon1'] += line.mon1 or 0.0
                aggregated[key]['vals']['mon2'] += line.mon2 or 0.0
                aggregated[key]['vals']['mon3'] += line.mon3 or 0.0
                aggregated[key]['vals']['mon4'] += line.mon4 or 0.0
                aggregated[key]['vals']['mon5'] += line.mon5 or 0.0
                aggregated[key]['vals']['mon6'] += line.mon6 or 0.0
                aggregated[key]['vals']['mon7'] += line.mon7 or 0.0
                aggregated[key]['vals']['mon8'] += line.mon8 or 0.0
                aggregated[key]['vals']['mon9'] += line.mon9 or 0.0
                aggregated[key]['vals']['mon10'] += line.mon10 or 0.0
                aggregated[key]['vals']['mon11'] += line.mon11 or 0.0
                aggregated[key]['vals']['mon12'] += line.mon12 or 0.0

                aggregated[key]['source_lines'] |= line

        for data in aggregated.values():
            new_line = self.env['procurement.plan.consol.line'].create(data['vals'])
            if data['source_lines']:
                new_line.consolidated_ids = [(6, 0, data['source_lines'].ids)]
        self.version += 0.1
        self.load_visibility = True


    @api.model_create_multi
    def create(self, vals_list):
        seq_obj = self.env['ir.sequence']
        
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = seq_obj.next_by_code('procurement.plan.consolidated') or 'New'

        records = super().create(vals_list)
        records._populate_unit_status()
        return records
    
    
    
    # def load_consolidated_lines(self):
    #     for rec in self:

    #         rec.consolidated_line_ids.unlink()

    #         domain = [
    #         ('state', '=', 'approved'),
    #         ('sub_status_id.status_type', '=', 'active'),
    #         ]
    #         if rec.fiscal_year:
    #             domain.append(('fiscal_year', '=', rec.fiscal_year.id))

    #         if rec.segment1:
    #             domain.append(('segment1','child_of',rec.segment1.id))

    #         plans = self.env['procurement.plan'].search(domain)

    #         consolidated_vals = []
    #         sequence = 1

    #         for plan in plans:
    #             for line in plan.line_ids:
    #                 consolidated_vals.append((0, 0, {
    #                     'sequence': sequence,
    #                     'segment1': plan.segment1.id,
    #                     'plan_id': plan.id,
    #                     'fiscal_year_id': plan.fiscal_year.id,
    #                     'plan_line_id': line.id, 
    #                     'category': line.category,
    #                     'categ_id': line.categ_id.id,
    #                     'description': line.description,
    #                     'estimated_amounts': line.estimated_amounts,
    #                 }))

    #                 sequence += 1

    #         rec.consolidated_line_ids = consolidated_vals

    def load_consolidated_lines(self):
        for rec in self:
            domain = [
                ('state', 'in', ['hod_approved']),
                '|', '|',
                ('sub_status_id.before_budget_approval', '=', True),
                ('sub_status_id.after_budget_approval', '=', True),
                ('sub_status_id.status_type', '=', 'active'),
            ]
            if rec.fiscal_year:
                domain.append(('fiscal_year', '=', rec.fiscal_year.id))
            if rec.segment1:
                domain.append(('segment1', 'child_of', rec.segment1.id))

            plans = self.env['procurement.plan'].search(domain)

            # Build grouped data
            grouped = {}
            for plan in plans:
                for line in plan.line_ids:
                    key = (plan.id, plan.segment1.id)
                    if key not in grouped:
                        grouped[key] = {
                            'plan_id': plan.id,
                            'segment1': plan.segment1.id,
                            'estimated_amounts': 0.0,
                        }
                    grouped[key]['estimated_amounts'] += (line.estimated_amounts or 0.0)

            # Build a map of existing lines by (plan_id, segment1)
            existing_lines = {
                (line.plan_id.id, line.segment1.id): line
                for line in rec.consolidated_line_ids
            }

            # Track which plan keys are still valid
            valid_keys = set(grouped.keys())
            existing_keys = set(existing_lines.keys())

            # 1. Update existing lines with latest amounts — preserve state
            for key, data in grouped.items():
                if key in existing_lines:
                    existing_line = existing_lines[key]
                    if existing_line.state == 'approved':
                        continue  # ← skip approved lines, don't touch them
                    existing_line.write({
                        'estimated_amounts': data['estimated_amounts'],
                        # state is NOT touched — preserved as-is
                    })

            # 2. Create new lines that don't exist yet
            sequence = max(rec.consolidated_line_ids.mapped('sequence') or [0]) + 1
            new_vals = []
            for key, data in grouped.items():
                if key not in existing_lines:
                    new_vals.append((0, 0, {
                        'sequence': sequence,
                        'plan_id': data['plan_id'],
                        'segment1': data['segment1'],
                        'estimated_amounts': data['estimated_amounts'],
                    }))
                    sequence += 1

            # 3. Remove lines whose plans no longer match the domain
            stale_keys = existing_keys - valid_keys
            for key in stale_keys:
                line = existing_lines[key]
                if line.state != 'approved':  # ← only unlink non-approved stale lines
                    line.unlink()

            if new_vals:
                rec.write({'consolidated_line_ids': new_vals})

            if not rec.is_in_review and new_vals:
                rec.is_in_review = True
                rec.write({'state': 'in_review'})
            
            
    @api.constrains('segment1', 'fiscal_year')
    def _check_unique_segment_year(self):
        for rec in self:
            if not rec.segment1 or not rec.fiscal_year:
                continue
    
            existing = self.search([
                ('id', '!=', rec.id),
                ('segment1', '=', rec.segment1.id),
                ('fiscal_year', '=', rec.fiscal_year.id),
            ], limit=1)
    
            if existing:
                raise ValidationError(_(
                    "A Consolidated Plan already exists for:\n"
                    "Segment: %s\n"
                    "Fiscal Year: %s"
                ) % (rec.segment1.display_name, rec.fiscal_year.display_name))
            

    def action_approve_all_lines(self):
        self.ensure_one()

        lines_to_approve = self.consolidated_line_ids.filtered(
            lambda l: l.state == 'hod_approved'
        )

        if not lines_to_approve:
            raise UserError(_("There are no plans pending approval."))

        # validate_tier() takes no arguments and, on tiers with Comment set,
        # only returns the comment pop-up. Approve the Ordonator's pending
        # review on each plan directly, as the batch Validate Tier on the plan
        # list does, with the comment filled in.
        approved = self.env['procurement.plan']
        for line in lines_to_approve:
            plan = line.plan_id
            if not plan:
                continue
            pending_reviews = plan.review_ids.filtered(
                lambda r: r.status == 'pending' and self.env.user in r.reviewer_ids
            )
            if not pending_reviews:
                continue
            pending_reviews.write({'comment': _("Approved via Approve All Plans")})
            plan.with_context(mass_validate=True)._validate_tier(pending_reviews)
            plan._update_counter({'review_deleted': True})
            approved |= plan

        if not approved:
            raise UserError(_(
                "None of the pending plans is waiting for your approval. "
                "Check that each unit has an Ordonator tier definition."
            ))

        self._check_all_lines_approved()

    # ── Unit reminders (Unit Submission Status board) ───────────────────
    # A manual nudge from the Ordonator to whoever a unit is waiting on. It
    # does not touch the tier validation / escalation set-up.
    REMINDABLE_STATUSES = ('not_started', 'pending', 'draft', 'pending_hod')

    def _check_can_send_reminders(self):
        self.ensure_one()
        user = self.env.user
        if (user == self.ordinator_id
                or user.has_group('base.group_system')
                or user.has_group('tbip_ifmis_procurement.group_ordinator_all_organization')):
            return
        raise UserError(_("Only the Ordonator of %s can send reminders to the units.", self.name))

    def _reminder_deadline(self, plan):
        if plan and plan.end_date:
            return plan.end_date
        calendar = self.env['planning.calendar'].sudo().search(
            [('fiscal_year_id', '=', self.fiscal_year.id)], order='id desc', limit=1)
        return calendar.review_end_date or False

    def _hod_tier_reviewers(self, unit):
        """HOD reviewers of the closest HOD tier definition covering the unit
        (the unit or one of its parents). Used when no HoD is set on the
        organisation, so a unit that has not started can still be reminded."""
        if 'tier.definition' not in self.env or not unit:
            return self.env['res.users']
        ordonator_action = self.env.ref(
            'tbip_procurement_plan_tier_validation.action_procurement_plan_hod_approve',
            raise_if_not_found=False)
        chain = []
        account = unit
        while account and account not in chain:
            chain.append(account)
            account = account.parent_id
        tiers = self.env['tier.definition'].sudo().search([
            ('model', '=', 'procurement.plan'),
            ('segment1', 'in', [a.id for a in chain]),
        ]).filtered(lambda t: not ordonator_action or t.server_action_id != ordonator_action)
        for account in chain:  # closest organisation first
            for tier in tiers.filtered(lambda t: t.segment1 == account):
                users = tier.reviewer_id | tier.reviewer_group_id.users
                if users:
                    return users
        return self.env['res.users']

    def _reminder_recipients(self, row):
        """Users the unit is waiting on, by status."""
        unit, plan = row.unit_id, row.plan_id
        hod = unit.hod_id or self._hod_tier_reviewers(unit)
        if row.status in ('not_started', 'pending'):
            return hod
        if row.status == 'draft':
            return plan.create_uid | hod
        if row.status == 'pending_hod':
            reviewers = plan.review_ids.filtered(lambda r: r.status == 'pending').mapped('reviewer_ids')
            return reviewers or hod
        return self.env['res.users']

    def action_send_unit_reminders(self, unit_status_ids):
        """Send a reminder for each given unit row. Returns a summary for the board."""
        self.ensure_one()
        self._check_can_send_reminders()
        rows = self.env['procurement.plan.unit.status'].browse(unit_status_ids).filtered(
            lambda r: r.consolidated_id == self)
        today = fields.Date.context_today(self)
        fy = self.fiscal_year.display_name or ''
        sent, not_due, no_recipient, today_already = [], [], [], []
        for row in rows:
            if row.status not in self.REMINDABLE_STATUSES:
                not_due.append(row)
                continue
            if row.last_reminder_date and fields.Date.context_today(self, row.last_reminder_date) == today:
                today_already.append(row)
                continue
            users = self._reminder_recipients(row).filtered(lambda u: u.active and u.partner_id)
            if not users:
                no_recipient.append(row)
                continue
            deadline = self._reminder_deadline(row.plan_id)
            deadline_txt = _(" by %(date)s", date=fields.Date.to_string(deadline)) if deadline else ''
            unit_label = row.unit_name or row.unit_id.display_name
            plan = row.plan_id.sudo()
            if plan:
                if row.status == 'pending_hod':
                    summary = _("Approve %(plan)s (APP %(fy)s)", plan=plan.name, fy=fy)
                    note = _("%(plan)s for %(unit)s is waiting for your approval%(by)s. "
                             "Reminder from the Ordonator (%(cons)s).",
                             plan=plan.name, unit=unit_label, by=deadline_txt, cons=self.name)
                else:
                    summary = _("Submit %(plan)s (APP %(fy)s)", plan=plan.name, fy=fy)
                    note = _("%(plan)s for %(unit)s is still in draft. Please complete and submit it%(by)s. "
                             "Reminder from the Ordonator (%(cons)s).",
                             plan=plan.name, unit=unit_label, by=deadline_txt, cons=self.name)
                for user in users:
                    plan.activity_schedule(
                        'mail.mail_activity_data_todo',
                        date_deadline=deadline or today,
                        summary=summary, note=note, user_id=user.id)
            else:
                body = _("Please prepare and submit the Annual Procurement Plan %(fy)s for %(unit)s%(by)s. "
                         "No plan has been created for this unit yet. Reminder from the Ordonator (%(cons)s).",
                         fy=fy, unit=unit_label, by=deadline_txt, cons=self.name)
                self.sudo().message_notify(
                    partner_ids=users.partner_id.ids,
                    subject=_("APP %(fy)s not started: %(unit)s", fy=fy, unit=unit_label),
                    body=body)
            self.env['procurement.plan.unit.reminder'].sudo().create({
                'consolidated_id': self.id,
                'unit_status_id': row.id,
                'unit_id': row.unit_id.id,
                'unit_name': unit_label,
                'plan_id': row.plan_id.id,
                'status': row.status,
                'user_ids': [(6, 0, users.ids)],
                'channel': 'activity' if row.plan_id else 'notification',
                'deadline': deadline or False,
                'sent_by_id': self.env.user.id,
            })
            row.sudo().write({
                'reminder_count': row.reminder_count + 1,
                'last_reminder_date': fields.Datetime.now(),
                'last_reminder_to': ', '.join(users.mapped('name')),
            })
            sent.append((row, users))
        if sent:
            # Short note: the first units only; the full list is the Reminder Log.
            items = Markup('').join(
                Markup('<li>%s &#8594; %s</li>') % (r.unit_name or r.unit_id.display_name, ', '.join(u.mapped('name')))
                for r, u in sent[:10])
            if len(sent) > 10:
                items += Markup('<li><i>%s</i></li>') % _(
                    "... and %(n)s more (see Reminder Log)", n=len(sent) - 10)
            self.message_post(body=Markup('%s<ul>%s</ul>') % (
                _("Reminders sent to %(n)s unit(s):", n=len(sent)), items))
        return {
            'sent': len(sent),
            'today_already': len(today_already),
            'no_recipient': len(no_recipient),
            'not_due': len(not_due),
            'no_recipient_units': [r.unit_name for r in no_recipient][:10],
        }

    def action_open_reminder_history(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reminder History - %s', self.name),
            'res_model': 'procurement.plan.unit.reminder',
            'view_mode': 'list',
            'views': [(self.env.ref('tbip_ifmis_procurement.view_procurement_plan_unit_reminder_list').id, 'list')],
            'search_view_id': [self.env.ref('tbip_ifmis_procurement.view_procurement_plan_unit_reminder_search').id],
            'domain': [('consolidated_id', '=', self.id)],
            'target': 'current',
            'context': {'create': False, 'edit': False, 'delete': False},
        }

    def get_reminder_preview(self, unit_status_ids):
        """Counts for the confirmation dialog, before anything is sent."""
        self.ensure_one()
        rows = self.env['procurement.plan.unit.status'].browse(unit_status_ids).filtered(
            lambda r: r.consolidated_id == self)
        today = fields.Date.context_today(self)
        res = {'remindable': 0, 'people': 0, 'no_recipient': 0, 'today_already': 0, 'not_due': 0}
        people = self.env['res.users']
        for row in rows:
            if row.status not in self.REMINDABLE_STATUSES:
                res['not_due'] += 1
            elif row.last_reminder_date and fields.Date.context_today(self, row.last_reminder_date) == today:
                res['today_already'] += 1
            else:
                users = self._reminder_recipients(row).filtered(lambda u: u.active and u.partner_id)
                if users:
                    res['remindable'] += 1
                    people |= users
                else:
                    res['no_recipient'] += 1
        res['people'] = len(people)
        return res


class ProcurementPlanUnitStatus(models.Model):
    _name = "procurement.plan.unit.status"
    _description = "Consolidated Plan Unit Submission Status"
    # units still to act listed first
    _order = "status_sequence, unit_name"

    consolidated_id = fields.Many2one(
        'procurement.plan.consolidated', ondelete='cascade', required=True)
    unit_id = fields.Many2one(
        'account.analytic.account', string='Unit / Organization')
    unit_code = fields.Char(string='Code')
    unit_name = fields.Char(string='Unit / Organization')
    plan_id = fields.Many2one('procurement.plan', string='Procurement Plan')
    status = fields.Selection([
        ('not_started', 'Not Started'),
        ('draft', 'Draft'),
        ('pending_hod', 'Waiting HOD'),
        ('submitted', 'Submitted'),
        ('awaiting_adhoc', 'Awaiting Ad Hoc'),
        ('approved', 'Approved'),
        # old value, rows built before 18.0.0.0.95, until the next refresh
        ('pending', 'Not Started'),
    ], string='Status', default='not_started')
    status_sequence = fields.Integer(compute='_compute_status_sequence', store=True)
    line_count = fields.Integer(string='Lines')
    plan_updated = fields.Datetime(related='plan_id.write_date', string='Last Update')
    reminder_count = fields.Integer(string='Reminders Sent', readonly=True)
    last_reminder_date = fields.Datetime(string='Last Reminder', readonly=True)
    last_reminder_to = fields.Char(string='Last Reminded', readonly=True)
    hod_id = fields.Many2one(related='unit_id.hod_id', string='HoD')
    remind_to = fields.Char(compute='_compute_remind_to', string='Remind To',
                            help="Who a reminder for this unit would go to now.")

    def _compute_remind_to(self):
        for row in self:
            if row.status in row.consolidated_id.REMINDABLE_STATUSES:
                users = row.consolidated_id._reminder_recipients(row).filtered(
                    lambda u: u.active and u.partner_id)
                row.remind_to = ', '.join(users.mapped('name'))
            else:
                row.remind_to = False
    currency_id = fields.Many2one(related='consolidated_id.currency_id')
    estimated_amounts = fields.Monetary(string='Est. Amount', currency_field='currency_id')

    @api.depends('status')
    def _compute_status_sequence(self):
        order = ['not_started', 'pending', 'draft', 'pending_hod',
                 'awaiting_adhoc', 'submitted', 'approved']
        for row in self:
            row.status_sequence = order.index(row.status) if row.status in order else 99

    def action_send_reminder(self):
        """List view header / Actions menu: remind the selected units."""
        totals = {'sent': 0, 'today_already': 0, 'no_recipient': 0, 'not_due': 0}
        for consolidated in self.mapped('consolidated_id'):
            res = consolidated.action_send_unit_reminders(
                self.filtered(lambda r: r.consolidated_id == consolidated).ids)
            for key in totals:
                totals[key] += res.get(key, 0)
        parts = [_("%s reminder(s) sent.", totals['sent'])]
        if totals['today_already']:
            parts.append(_("%s already reminded today.", totals['today_already']))
        if totals['no_recipient']:
            parts.append(_("%s with no HoD / approver set.", totals['no_recipient']))
        if totals['not_due']:
            parts.append(_("%s already submitted or approved.", totals['not_due']))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Reminders"),
                'message': ' '.join(parts),
                'type': 'success' if totals['sent'] else 'warning',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_open_plan(self):
        self.ensure_one()
        if not self.plan_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'procurement.plan',
            'res_id': self.plan_id.id,
            'view_mode': 'form',
            'target': 'current',
        }


class ProcurementPlanUnitReminder(models.Model):
    """One reminder sent from the Unit Submission Status board (audit log)."""
    _name = "procurement.plan.unit.reminder"
    _description = "Consolidated Plan Unit Reminder"
    _order = "create_date desc, id desc"

    consolidated_id = fields.Many2one(
        'procurement.plan.consolidated', string='Consolidated Plan',
        ondelete='cascade', required=True, index=True)
    unit_status_id = fields.Many2one('procurement.plan.unit.status', ondelete='set null')
    unit_id = fields.Many2one('account.analytic.account', string='Organization')
    unit_name = fields.Char(string='Unit')
    plan_id = fields.Many2one('procurement.plan', string='Plan')
    status = fields.Selection(
        lambda self: self.env['procurement.plan.unit.status']._fields['status'].selection,
        string='Status When Sent')
    user_ids = fields.Many2many('res.users', string='Sent To')
    channel = fields.Selection([
        ('activity', 'To-Do on the plan'),
        ('notification', 'Notification + email'),
    ], string='Sent As')
    deadline = fields.Date(string='Deadline Given')
    sent_by_id = fields.Many2one('res.users', string='Sent By')
    create_date = fields.Datetime(string='Sent On', readonly=True)
