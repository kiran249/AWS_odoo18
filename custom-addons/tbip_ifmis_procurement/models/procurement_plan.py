from odoo import models, fields, api,_
from odoo.exceptions import UserError,ValidationError
from markupsafe import Markup
from lxml import etree
import json
from datetime import date
from .procurement_plan_line import segment_no_create


class ProcurementPlan(models.Model):
    _name = "procurement.plan"
    _description = "Procurement Plan"
    _inherit = ["mail.thread", "mail.activity.mixin","auth.document.mixin"]
    _order = "id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, 
                       index=True, default=lambda self: 'New')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('hod_approved', 'HOD Approved'),
        ('approved', 'Ordinator Approved'),
        ('cancel', 'Cancelled')
        ], 'Status', default='draft', index=True, required=True, readonly=True, copy=False, tracking=True)

    department_id = fields.Many2one("hr.department", string="Department")
    created_by = fields.Many2one("res.users", string="Created By", default=lambda self: self.env.user, tracking=True)
    ordinator_id = fields.Many2one("res.users", string="Ordinator")
    ordinator_barcode = fields.Char(string="Badge ID")
    currency_id = fields.Many2one("res.currency", string="Currency", required=True,
                    default=lambda self: self.env.company.currency_id.id)
    line_ids = fields.One2many("procurement.plan.line", "plan_id", string="Plan Lines")
    
    amount_total = fields.Monetary(
        string="Total Value", currency_field="currency_id",
        compute="_compute_amount_total", store=True, tracking=True
    )
    
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1", required=True,
                               default=lambda self: self.env.user.segment1_id.id)
    sub_status_id = fields.Many2one('sub.status',string="Sub Status")
    status_type=fields.Selection(related="sub_status_id.status_type")
    planned_on = fields.Date(string="Planned On")
    hod_id= fields.Many2one('res.users', string="HOD")
    segment_has_parent = fields.Boolean(
        compute="_compute_segment_has_parent",
        store=True
    )
    # planning_calendar_id=fields.Many2one('planning.calendar',string="Planning Calendar",
    #                                           default=lambda self: self.env['planning.calendar'].search([
    #                                             ('state', '=', 'open')],limit=1))
    planning_calendar_id = fields.Many2one(
    'planning.calendar',
    string="Planning Calendar",
    default=lambda self: self.env['planning.calendar'].search(
        [('state', '=', 'open')],
        limit=1
    ),
    required=True,
    )
    readonly_fields = fields.Boolean(
        compute="_compute_readonly_fields_locked",
        store=False
    )
    planning_calendar_date_from=fields.Date(related="planning_calendar_id.date_from",store=True)
    planning_calendar_date_to=fields.Date(related="planning_calendar_id.date_to",store=True)
    end_date=fields.Date(string="End Date", related="planning_calendar_id.review_end_date",store=True)
    update_end_date = fields.Date(string="Update Until", related="planning_calendar_id.update_end_date")
    budget_approved = fields.Boolean(string="Budget Approved")
    fy_budget_approved = fields.Boolean(
        string="Fiscal Year Budget Approved",
        related="fiscal_year.is_budget_approved", store=True)
    active = fields.Boolean(default=True)
    cancel_message = fields.Text("Message",compute="_compute_cancel_message",store=True)
    is_readonly = fields.Boolean(string="Read-Only after To Date",compute="_compute_is_readonly",store=True)
    fiscal_year = fields.Many2one('account.fiscal.year', string="Fiscal Year", compute='_compute_fiscal_year',
                                   store=True, readonly=True, tracking=True)
    procurement_type = fields.Selection(selection=[("central", "Central"), ("provincial", "Provincial"), ("public", "Public")]) 

    has_adhoc_lines = fields.Boolean(
    compute='_compute_has_adhoc_lines', store=False)
    
    adhoc_project_count = fields.Integer(
    compute='_compute_adhoc_project_count',
    store=False,
    )
    awaiting_adhoc_approval = fields.Boolean(
        string='Awaiting Ad Hoc Project Approval',
        compute='_compute_awaiting_adhoc_approval',
        store=False,
    )

    @api.depends('state', 'line_ids.adhoc_project_state')
    def _compute_awaiting_adhoc_approval(self):
        for rec in self:
            pending = rec.line_ids.filtered(
                lambda l: l.adhoc_project_state in ('draft', 'pending')
            )
            rec.awaiting_adhoc_approval = bool(
                rec.state == 'hod_approved' and pending
            )

    has_updated_lines = fields.Boolean(
        string='Has Updated Lines',
        compute='_compute_has_updated_lines',
    )

    @api.depends('line_ids.is_updated')
    def _compute_has_updated_lines(self):
        for rec in self:
            rec.has_updated_lines = any(rec.line_ids.mapped('is_updated'))

    def action_refresh_project_lines(self):
        """Re-pull segments/amount from the linked projects for flagged lines.
        Only on editable (draft) plans."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_(
                "Lines can only be refreshed while the plan is in Draft."
            ))
        self.line_ids.filtered('is_updated')._refresh_from_project()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_fetch_available_budget(self):
        """Fetch the approved budget for every plan line from the approved
        budget distribution (per-line exact segment + budget code match).
        Lines whose estimate now exceeds the approved budget are listed so
        they can be found among many lines (they also show in red)."""
        self.ensure_one()
        self.line_ids._fetch_available_budget()
        reload = {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        over = self.line_ids.filtered(
            lambda l: l.available_budget_amount
            and l.estimated_amounts > l.available_budget_amount)
        # Lines with no matching approved budget: say what is missing.
        none = self.line_ids.filtered(lambda l: not l.available_budget_amount)
        if not over and not none:
            return reload
        name = lambda l: (l.procurement_plan_item_id or l.description
                          or _("Line %(seq)s", seq=l.sequence))
        messages, titles = [], []
        if over:
            titles.append(_("%(n)s line(s) exceed the approved budget", n=len(over)))
            messages += [_("%(line)s: estimate %(est)s, approved %(amt)s",
                           line=name(l), est='{:,.2f}'.format(l.estimated_amounts),
                           amt='{:,.2f}'.format(l.available_budget_amount)) for l in over]
        if none:
            titles.append(_("%(n)s line(s) have no matching budget", n=len(none)))
            messages += ["%s: %s" % (name(l), l._budget_match_hint()) for l in none]
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': " / ".join(titles),
                # notifications ignore line breaks: one bullet per line
                'message': "  ".join("• %s" % m for m in messages),
                'type': 'warning',
                'sticky': True,
                'next': reload,
            },
        }

    def _check_update_period(self):
        """Approved plans can only be revised up to the Planning Calendar's
        Procurement Plan Update End Date (no limit when it is empty)."""
        today = fields.Date.context_today(self)
        for rec in self:
            end = rec.planning_calendar_id.update_end_date
            if end and today > end:
                raise UserError(_(
                    "The procurement plan update period for %(cal)s ended on "
                    "%(end)s. The plan can no longer be revised."
                ) % {'cal': rec.planning_calendar_id.name, 'end': end})

    # ──────────────────────────────────────────────────────────────────
    # Revisions smart button
    #
    # tbip_revision provisions x_revision_count / x_unrevisioned_name as
    # manual fields when its config is Enabled, but never injects a button to
    # reach them. The button is added here rather than there so upgrading or
    # reconfiguring tbip_revision cannot collide with it.
    #
    # Nothing below is referenced from XML except revision_sibling_count,
    # which is ours. The manual fields are read through `in self._fields`
    # guards, so if the revision config is disabled - and the manual fields
    # disappear with it - the count falls to zero, the button hides, and the
    # form still loads. A view that named x_revision_count directly would
    # fail to parse the moment that field went away.
    # ──────────────────────────────────────────────────────────────────
    revision_sibling_count = fields.Integer(
        string='Revisions',
        compute='_compute_revision_sibling_count',
        help="Number of other revisions sharing this plan's original "
             "reference, active or archived.")

    def _revision_base_name(self):
        """The reference every generation of this plan shares."""
        self.ensure_one()
        if 'x_unrevisioned_name' in self._fields:
            return self.x_unrevisioned_name or self.name
        return self.name

    is_revision = fields.Boolean(
        string='Is a Revision',
        compute='_compute_is_revision',
        help="True for a revised plan (-01, -02, ...); used to show the "
             "Previous Est. Amount column only where there is a previous version.")

    def _compute_revision_sibling_count(self):
        has_count = 'x_revision_count' in self._fields
        for rec in self:
            rec.revision_sibling_count = (
                (rec.x_revision_count or 0) if has_count else 0)

    removed_line_ids = fields.One2many(
        'procurement.plan.line',
        string='Removed Lines',
        compute='_compute_removed_line_ids',
        # Archived lines are dropped when an x2many is read unless the field
        # itself switches active_test off.
        context={'active_test': False},
        help="Lines removed from this revision. They are archived (kept for "
             "audit) and left out of totals and budget checks.")

    def _compute_is_revision(self):
        has_number = 'x_revision_number' in self._fields
        for rec in self:
            rec.is_revision = bool(rec.x_revision_number) if has_number else False

    @api.depends('line_ids')
    def _compute_removed_line_ids(self):
        Line = self.env['procurement.plan.line'].with_context(active_test=False)
        for rec in self:
            plan_id = rec._origin.id
            rec.removed_line_ids = Line.search([
                ('plan_id', '=', plan_id), ('active', '=', False),
            ]) if plan_id and rec.is_revision else Line.browse()

    def action_view_revisions(self):
        """List every generation of this plan, archived ones included."""
        self.ensure_one()
        base_name = self._revision_base_name()
        domain = [('id', '=', self.id)]
        if base_name and 'x_unrevisioned_name' in self._fields:
            domain = ['|',
                      ('x_unrevisioned_name', '=', base_name),
                      ('name', '=', base_name)]
        return {
            'type': 'ir.actions.act_window',
            'name': _('Revisions of %s') % base_name,
            'res_model': 'procurement.plan',
            'view_mode': 'list,form',
            'domain': domain,
            # Archived generations are the point of the button, so the usual
            # active filter has to be off.
            'context': {'active_test': False},
        }

    # ──────────────────────────────────────────────────────────────────
    # Carry forward what last year did not execute (SCM)
    # ──────────────────────────────────────────────────────────────────
    def _find_previous_year_plans(self):
        """Every approved plan for the same Organisation in the fiscal year
        immediately before this one. An Organisation can have more than one
        (one per department, or several submissions), and all of them count.

        Matched on segment1 alone: it is required on every plan, whereas
        Department is optional and is blank on older records, which would
        silently find nothing. Archived plans are old versions kept by a
        revision and are left out by the default active filter.
        """
        self.ensure_one()
        fy = self.fiscal_year
        if not fy or not fy.date_from or not self.segment1:
            return self.browse()
        previous_fy = self.env['account.fiscal.year'].search(
            [('date_to', '<', fy.date_from)], order='date_to desc', limit=1)
        if not previous_fy:
            return self.browse()
        return self.search([
            ('fiscal_year', '=', previous_fy.id),
            ('segment1', '=', self.segment1.id),
            ('state', '=', 'approved'),
            ('id', '!=', self.id),
        ], order='id')

    def _carry_forward_candidates(self, previous_plans):
        """Previous-year lines that can be offered for this plan (CRP2-T06-12):
        nothing spent on them yet (no purchase order or contract on the line or
        any earlier version of it), not already carried forward to a plan, and
        not already in this one. Partly used lines are left out: they continue
        in their own year."""
        self.ensure_one()
        claims = self.env['procurement.plan.line']._carry_forward_claims()
        here = set(self.line_ids.mapped('carried_from_line_id').ids)
        candidates = self.env['procurement.plan.line']
        for line in previous_plans.mapped('line_ids').filtered('active'):
            if line.id in here or line.id in claims:
                continue
            if (line.estimated_amounts or 0.0) <= 0:
                continue
            currency = line.currency_id or self.env.company.currency_id
            if not currency.is_zero(line._committed_on_version_chain()):
                continue
            candidates |= line
        return candidates

    def action_fetch_previous_year_pending(self):
        """Offer last year's unexecuted plan lines for this plan.

        Opens a list of the candidate lines to tick. Only the ticked lines are
        added, and from then on they are blocked in the previous year (no new
        purchase order or contract). Removing an added line from this plan, or
        cancelling the plan, releases it again.
        """
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_(
                "Previous-year items can only be pulled while the plan is "
                "in Draft."
            ))

        previous_plans = self._find_previous_year_plans()
        if not previous_plans:
            raise UserError(_(
                "No approved procurement plan was found for %(segment)s in "
                "the previous financial year, so there is nothing to pull."
            ) % {'segment': self.segment1.display_name or _('this organisation')})

        candidates = self._carry_forward_candidates(previous_plans)
        if not candidates:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Nothing to Pull"),
                    'message': _(
                        "Nothing to pull from %(plans)s: every line already has "
                        "a purchase order or contract, or has already been "
                        "carried forward."
                    ) % {'plans': ', '.join(previous_plans.mapped('display_name'))},
                    'type': 'info',
                    'sticky': False,
                },
            }

        wizard = self.env['procurement.plan.carry.forward.wizard'].create({
            'plan_id': self.id,
            'previous_plan_ids': [(6, 0, previous_plans.ids)],
            'line_ids': [(0, 0, {'source_line_id': line.id}) for line in candidates],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _("Fetch Pending from Previous Year"),
            'res_model': 'procurement.plan.carry.forward.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _carry_forward_lines(self, source_lines):
        """Copy the chosen previous-year lines into this plan. Each copy points
        back at its source line, which blocks that line in its own year."""
        self.ensure_one()
        sequence = max(self.line_ids.mapped('sequence') or [0])
        created = self.env['procurement.plan.line']
        for line in source_lines:
            sequence += 1
            new_line = line.copy({
                'plan_id': self.id,
                'sequence': sequence,
                'qty': line.qty,
                'estimated_amounts': line.estimated_amounts,
                'po_amount': 0.0,
                'remaining_balance': 0.0,
                'is_carried_forward': True,
                'carried_from_line_id': line.id,
                'origin_line_id': False,
                'is_carried_over': False,
                'is_updated': False,
                'active': True,
            })
            # One2many fields are not copied by default, and the L2 detail
            # rows carry the segments and budget code the budget match needs.
            for detail in line.product_detail_ids:
                new_detail = detail.copy({'line_id': new_line.id})
                for segment in detail.segment_detail_ids:
                    segment.copy({'product_detail_id': new_detail.id})
            created |= new_line
        if not created:
            return created

        created._generate_procurement_plan_item_id()
        fy_name = self.fiscal_year.display_name or ''
        self.message_post(body=_(
            "Pulled %(count)s line(s) forward from the previous year: %(lines)s. "
            "They are now blocked in their own year; removing a line here "
            "releases it."
        ) % {
            'count': len(created),
            'lines': ', '.join(source_lines.mapped('display_name')),
        })
        for plan in source_lines.mapped('plan_id'):
            moved = source_lines.filtered(lambda l: l.plan_id == plan)
            plan.message_post(body=_(
                "%(lines)s carried forward to %(plan)s (%(fy)s). These lines can no "
                "longer be used for a purchase order or contract in this year."
            ) % {
                'lines': ', '.join(moved.mapped('display_name')),
                'plan': self.display_name,
                'fy': fy_name,
            })
        return created

    def action_dismiss_project_banner(self):
        self.ensure_one()
        self.line_ids.write({'is_updated': False})
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.depends('line_ids.adhoc_project_id')
    def _compute_adhoc_project_count(self):
        Project = self.env['project.project']
        # tbip_ifmis_procurement does not depend on tbip_project; guard against
        # the ad hoc fields being absent when tbip_project is not installed.
        has_adhoc = 'is_adhoc' in Project._fields and 'procurement_plan_id' in Project._fields
        for rec in self:
            # In edit mode the record is a NewId, so use _origin.id to count
            # against the real saved plan (otherwise the count reads 0 and the
            # Ad Hoc columns disappear while editing).
            plan_id = rec._origin.id
            rec.adhoc_project_count = Project.search_count([
                ('is_adhoc', '=', True),
                ('procurement_plan_id', '=', plan_id),
            ]) if (has_adhoc and plan_id) else 0

            
    @api.depends('line_ids.adhoc_project_id')
    def _compute_has_adhoc_lines(self):
        for rec in self:
            rec.has_adhoc_lines = any(rec.line_ids.mapped('adhoc_project_id'))
           
    @api.constrains('segment1')
    def _check_unique_segment1(self):
        restrict = self.env['ir.config_parameter'].sudo().get_param(
            'tbip_ifmis_procurement.restrict_duplicate_organization',
            default=False,
        )

        if not restrict:
            return

        for rec in self:
            if not rec.segment1:
                continue

            duplicate = self.search([
                ('segment1', '=', rec.segment1.id),
                ('id', '!=', rec.id),
            ], limit=1)

            if duplicate:
               raise ValidationError(_(
                    "The organization '%s' is already used by procurement plan '%s'. "
                    "Each organization can only be assigned to one plan."
                ) % (rec.segment1.display_name, duplicate.name))
            
    # def action_create_project(self):
    #     self.ensure_one()
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': 'Create Capital Project',
    #         'res_model': 'project.project',
    #         'view_mode': 'form',
    #         'target': 'current',
    #         'context': {'default_procurement_plan_id': self.id},
    #     }

    def action_create_adhoc_project(self):
        self.ensure_one()
        projects = self.env['project.project'].search([
            ('is_adhoc', '=', True),
            ('procurement_plan_id', '=', self.id),
        ])
        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'project.project',
            'target': 'current',
            'context': {
                'default_is_adhoc': True,
                'default_procurement_plan_id': self.id,
            },
        }
        if projects:
            # One or more already linked → show them as a list
            action.update({
                'name': 'Ad Hoc Projects',
                'view_mode': 'list,form',
                'domain': [('id', 'in', projects.ids)],
            })
        else:
            # None yet → open a blank project form to create one
            action.update({
                'name': 'Create Ad Hoc Project',
                'view_mode': 'form',
            })
        return action

    

    @api.depends('planning_calendar_id')
    def _compute_fiscal_year(self):
        for rec in self:
            rec.fiscal_year = rec.planning_calendar_id.fiscal_year_id
    
    def _compute_readonly_fields_locked(self):
        module_installed = bool(
            self.env['ir.module.module'].sudo().search([
                ('name', '=', 'tbip_procurement_plan_tier_validation'),
                ('state', '=', 'installed')
            ], limit=1)
        )

        for rec in self:
            if module_installed:
                rec.readonly_fields = bool(rec.review_ids)
            else:
                rec.readonly_fields = False

    @api.depends('segment1')
    def _compute_segment_has_parent(self):
        for rec in self:
            rec.segment_has_parent = bool(rec.segment1.parent_id)

    @api.depends('planning_calendar_id', 'planning_calendar_id.date_to')
    def _compute_is_readonly(self):
        today = fields.Date.today()
        for rec in self:
            if rec.planning_calendar_id and rec.planning_calendar_id.date_to:
                rec.is_readonly = today > rec.planning_calendar_id.date_to
            else:
                rec.is_readonly = False
   
         
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        user = self.env.user
        if 'segment1' in fields_list and getattr(user, 'segment1_id', False):
            res['segment1'] = user.segment1_id.id
            res['ordinator_id'] = user.segment1_id.ordinator_id.id
            res['hod_id'] = user.segment1_id.hod_id.id if user.segment1_id.hod_id else False
            
        if 'sub_status_id' in fields_list:
            sub_status = self.env['sub.status'].search([
                ('status_type', '=', 'new'),
                ('model_ids.model', '=', 'procurement.plan')
            ], limit=1)
            res['sub_status_id'] = sub_status.id if sub_status else False
            
        return res

    # @api.model
    # def get_views(self, views, options=None):
    #     res = super().get_views(views, options)
    #
    #     form_meta = res['views'].get('form')
    #     if not form_meta:
    #         return res
    #
    #     arch_str = form_meta.get('arch')
    #     if not arch_str:
    #         return res
    #
    #     try:
    #         if isinstance(arch_str, bytes):
    #             arch = etree.fromstring(arch_str)
    #         else:
    #             arch = etree.fromstring(arch_str.encode('utf-8'))
    #     except Exception as e:
    #         return res
    #
    #     user = self.env.user
    #     company_allowed_plans = self.env.company.allowed_analytic_plan_ids
    #
    #     fiscal_year_id = self._get_current_fiscal_year(options)
    #     print("-----------------------------fiscal_year_id",fiscal_year_id)
    #     fiscal_year = self.env['account.fiscal.year'].browse(fiscal_year_id) if fiscal_year_id else False
    #     period_codes = [p.code for p in fiscal_year.period_ids.sorted(key=lambda r: r.sequence)] if fiscal_year else []
    #
    #     for node in arch.xpath("//field"):
    #         field_name = node.get("name")
    #         if not field_name:
    #             continue
    #
    #         if field_name.startswith("segment"):
    #             plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
    #             if not plan or plan not in company_allowed_plans:
    #                 node.set("column_invisible", "1")
    #                 try:
    #                     modifiers = json.loads(node.get('modifiers') or '{}')
    #                 except Exception:
    #                     modifiers = {}
    #                 modifiers['column_invisible'] = True
    #                 node.set('modifiers', json.dumps(modifiers))
    #                 continue
    #
    #             node.set("string", plan.name or field_name.capitalize())
    #             allowed_field = f'allowed_{field_name}_ids'
    #             allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
    #             allowed_ids = allowed_values.ids
    #             if allowed_ids:
    #                 node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
    #             else:
    #                 node.set("domain", "[('id','=',False),('block_entries','=',False)]")
    #             continue
    #
    #         if field_name.startswith("mon"):
    #             try:
    #                 idx = int(field_name.replace("mon", "")) - 1
    #             except ValueError:
    #                 continue
    #             if idx < len(period_codes):
    #                 node.set("string", period_codes[idx])
    #             else:
    #                 node.set("string", field_name.capitalize())
    #
    #     form_meta['arch'] = etree.tostring(arch, encoding='unicode')
    #
    #     tree_meta = res['views'].get('list')
    #     if tree_meta and tree_meta.get('arch'):
    #         try:
    #             tree_arch = etree.fromstring(tree_meta['arch'].encode('utf-8'))
    #         except Exception:
    #             return res
    #
    #         company = self.env.company
    #
    #         for btn in tree_arch.xpath("//header/button"):
    #             btn_name = btn.get("name")
    #
    #             # if btn_name == "action_payment_validate_tier":
    #             #     if company.mass_validate_label:
    #             #         btn.set("string", company.mass_validate_label)
    #             #
    #             # elif btn_name == "action_payment_reject_tier":
    #             #     if company.mass_reject_label:
    #             #         btn.set("string", company.mass_reject_label)
    #
    #         tree_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')
    #     return res
    
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
    
        company = self.env.company
        company_allowed_plans = company.allowed_analytic_plan_ids
        # The company's 5 configured project segments always show, in whatever
        # slot the config assigns them (works on any segment layout).
        project_plan_segments = {
            p.segments for p in (
                company.project_org_plan_id, company.project_programme_plan_id,
                company.project_geo_plan_id, company.project_funding_plan_id,
                company.project_analytic_plan_id,
            ) if p and p.segments
        }
        user = self.env.user

        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
    
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
    
            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue
    
            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue
    
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )
    
                # Show if the plan is allowed OR it is one of the company's 5
                # configured project segments; label always from the plan name.
                is_project_seg = field_name in project_plan_segments
                if not plan or (plan not in company_allowed_plans
                                and not is_project_seg):
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                segment_no_create(node)
                node.set("string", plan.name or field_name.capitalize())
    
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
    
                if allowed_ids:
                    node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
                else:
                    node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
        return res


    # def _get_current_fiscal_year(self, options=None):
    #     """
    #     Return the fiscal year id of the procurement.plan record being opened.
    #     """
    #     fy_id = False
    #     res_id = options.get('res_id') if options else None
    #     if res_id:
    #         plan = self.browse(res_id) 
    #         fy_id = plan.fiscal_year.id if plan.fiscal_year else False
    #     return fy_id


    def unlink(self):
        if self.env.uid not in [1, 2] and not self.env.user.has_group("base.group_system"):
            raise UserError(
                _("You do not have the rights to delete procurement plans. Only Administrators can delete.")
            )

        for record in self:
            if record.state == "approved" and self.env.uid not in [1, 2]:
                raise UserError(
                    _("You cannot delete Procurement Plans in Approved state.")
                )

        return super(ProcurementPlan, self).unlink()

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
            
    
    @api.onchange('planning_calendar_id')
    def _onchange_planning_calendar_id(self):
        for rec in self:
            if rec.planning_calendar_id:
                calendar = self.env['planning.calendar'].browse(rec.planning_calendar_id.id)
                rec.fiscal_year  = calendar.fiscal_year_id.id if calendar.fiscal_year_id else False
            else:
                rec.fiscal_year = False

            
    @api.onchange("segment1")
    def _onchange_segment1_id(self):
        for rec in self:
            if rec.segment1 and rec.segment1.ordinator_id:
                rec.ordinator_id = rec.segment1.ordinator_id.id
                rec.hod_id = rec.segment1.hod_id.id if rec.segment1.hod_id else False
            else:
                rec.ordinator_id = False
    
    def copy(self, default=None):
        """Copy a plan (e.g. a tbip_revision deep copy) WITHOUT auto-subscribing
        followers or tracking, so a revision starts with a clean audit trail and
        never hits "a partner cannot follow twice the same object". `default` is
        passed straight through untouched (Odoo 18 may hand it as a dict or a
        per-record list)."""
        return super(
            ProcurementPlan,
            self.with_context(
                mail_create_nosubscribe=True,
                mail_auto_subscribe_no_notify=True,
                tracking_disable=True,
            ),
        ).copy(default)

    def copy_data(self, default=None):
        """A revision (deep copy, e.g. from tbip_revision) starts with a clean
        mail/audit and document state - never carry over followers, messages,
        activities or authorization documents. This also avoids the SQL error
        "a partner cannot follow twice the same object" when the source and its
        copy would otherwise share followers. (Odoo 18: copy_data returns a
        list of vals dicts - one per record.)"""
        vals_list = super().copy_data(default=default)
        for vals in vals_list:
            vals.pop('message_follower_ids', None)
            vals.pop('message_ids', None)
            vals.pop('activity_ids', None)
            vals.pop('document_record_ids', None)
        return vals_list

    @api.model_create_multi
    def create(self, vals_list):
        seq_obj = self.env['ir.sequence']

        for vals in vals_list:
            calendar = self.env['planning.calendar'].browse(
                vals.get('planning_calendar_id')
            ) or self.env['planning.calendar'].search([
                ('state', '=', 'open')
            ], limit=1)

            if calendar.date_to and calendar.date_to < fields.Date.today():
                raise ValidationError(
                    _("The selected Planning Calendar period has ended.")
                )

            if vals.get('name', 'New') == 'New':
                vals['name'] = seq_obj.next_by_code('procurement.plan') or 'New'

        return super().create(vals_list)

    def write(self, vals):
        # tbip_revision points the plan it revised (and its older generations)
        # at the new revision. Only the plan that was current until now is the
        # source the new revision's lines were copied from.
        revision_sources = self.browse()
        if vals.get('x_current_revision_id'):
            revision_sources = self.filtered(lambda r: not r.x_current_revision_id)
        res = super().write(vals)
        for rec in revision_sources:
            rec._link_revision_lines()
        if vals.get('state') == 'approved':
            self._move_contract_links_to_revision()
        # When a plan is archived (e.g. superseded by a revision, active=False),
        # mark its sub-status Inactive and drop it from consolidation - an
        # archived plan must never appear in the consolidated view even if it was
        # previously approved.
        if 'active' in vals and not vals.get('active'):
            inactive = self.env['sub.status'].search([
                ('status_type', '=', 'inactive'),
                ('model_ids.model', '=', 'procurement.plan'),
            ], limit=1)
            if inactive:
                to_set = self.filtered(
                    lambda r: r.sub_status_id.id != inactive.id)
                if to_set:
                    super(ProcurementPlan, to_set).write(
                        {'sub_status_id': inactive.id})
            cons_lines = self.env['procurement.plan.consolidated.lines'].sudo(
            ).search([('plan_id', 'in', self.ids)])
            if cons_lines:
                cons_lines.unlink()
        return res

    # ──────────────────────────────────────────────────────────────────
    # Revision line lineage (SCM.P01.2.2 / P01.2.8 / P01.3.10 / P01.2.10)
    # ──────────────────────────────────────────────────────────────────
    def _link_revision_lines(self):
        """Point each line of this plan's new revision at the line it was copied
        from. The revision copies the lines in order, so they pair up by
        position; failing that (counts differ), by Procurement Plan Item ID."""
        self.ensure_one()
        revision = self.x_current_revision_id
        if not revision:
            return
        key = lambda l: (l.sequence, l.id)
        old_lines = self.line_ids.sorted(key)
        new_lines = revision.line_ids.sorted(key)
        if len(old_lines) == len(new_lines):
            pairs = zip(new_lines, old_lines)
        else:
            by_item = {l.procurement_plan_item_id: l
                       for l in old_lines if l.procurement_plan_item_id}
            pairs = ((l, by_item.get(l.procurement_plan_item_id))
                     for l in new_lines)
        for new_line, old_line in pairs:
            new_line.origin_line_id = old_line.id if old_line else False

    def _move_contract_links_to_revision(self):
        """Once a revision is approved, contracts/POs raised against the
        previous version's lines follow the matching line of this version."""
        if 'purchase.order.procurement.line' not in self.env:
            return
        Link = self.env['purchase.order.procurement.line'].sudo()
        for line in self.mapped('line_ids').filtered('origin_line_id'):
            links = Link.search([
                ('procurement_plan_line_id', '=', line.origin_line_id.id)])
            if links:
                links.write({'procurement_plan_line_id': line.id})

    def _check_line_amounts_positive(self):
        """Every line's Est. Amount must be greater than zero."""
        for rec in self:
            bad = rec.line_ids.filtered(lambda l: l.estimated_amounts <= 0)
            if bad:
                raise UserError(_(
                    "Est. Amount must be greater than zero on:\n%s"
                ) % "\n".join(
                    "- %s" % (l.procurement_plan_item_id or l.description
                              or _("Line %(seq)s", seq=l.sequence))
                    for l in bad))

    def _check_details_within_line_estimates(self):
        """A line's Level 2 details must not total more than its Est. Amount."""
        for rec in self:
            bad = []
            for line in rec.line_ids:
                total = sum(line.product_detail_ids.mapped('estimated_amounts'))
                if line.product_detail_ids and total > line.estimated_amounts:
                    bad.append("- %s: details %s > Est. Amount %s" % (
                        line.procurement_plan_item_id or line.description
                        or _("Line %s") % line.sequence,
                        '{:,.2f}'.format(total),
                        '{:,.2f}'.format(line.estimated_amounts)))
            if bad:
                raise UserError(_(
                    "Level 2 details exceed the line's Est. Amount. Lower the "
                    "details or raise the Est. Amount on:\n%s"
                ) % "\n".join(bad))

    _REVISION_TRACKED_FIELDS = (
        'estimated_amounts', 'budget_code_id', 'category', 'categ_id',
        'description', 'qty',
    ) + tuple(f'segment{i}' for i in range(1, 11))

    def _log_revision_line_changes(self):
        """Post to the chatter how this revision's lines differ from the
        previous version: changed values (before -> after), added and removed
        lines. Does nothing for a plan that is not a revision."""
        Line = self.env['procurement.plan.line']

        def _show(line, fname):
            value = line[fname]
            field = line._fields[fname]
            if field.type == 'many2one':
                return value.display_name or '-'
            if field.type == 'selection':
                return dict(field._description_selection(self.env)).get(value) or '-'
            if field.type == 'monetary':
                return '{:,.2f}'.format(value or 0.0)
            return value if value not in (False, None, '') else '-'

        for rec in self:
            removed = Line.with_context(active_test=False).search([
                ('plan_id', '=', rec.id), ('active', '=', False),
                ('origin_line_id', '!=', False)])
            if not rec.line_ids.filtered('origin_line_id') and not removed:
                continue
            items = []
            for line in rec.line_ids.sorted(lambda l: (l.sequence, l.id)):
                label = line.procurement_plan_item_id or _("Line %s") % line.sequence
                origin = line.origin_line_id
                if not origin:
                    items.append(_("%(line)s: added (Est. Amount %(amount)s)") % {
                        'line': label, 'amount': _show(line, 'estimated_amounts')})
                    continue
                for fname in self._REVISION_TRACKED_FIELDS:
                    if line[fname] != origin[fname]:
                        items.append(_("%(line)s: %(field)s %(old)s → %(new)s") % {
                            'line': label,
                            'field': line._fields[fname].string,
                            'old': _show(origin, fname),
                            'new': _show(line, fname),
                        })
            for line in removed:
                items.append(_("%(line)s: removed (Est. Amount %(amount)s)") % {
                    'line': line.procurement_plan_item_id or _("Line %s") % line.sequence,
                    'amount': _show(line, 'estimated_amounts')})
            if not items:
                items.append(_("No line changes from the previous version."))
            rec.message_post(body=Markup("%s<ul>%s</ul>") % (
                _("Line changes from the previous version:"),
                Markup().join(Markup("<li>%s</li>") % item for item in items)))

    # @api.model_create_multi
    # def create(self, vals_list):
    #     seq_obj = self.env['ir.sequence']
        
    #     for vals in vals_list:
    #         if vals.get('name', 'New') == 'New':
    #             vals['name'] = seq_obj.next_by_code('procurement.plan') or 'New'
        
    #     return super().create(vals_list)

    
    
    def _add_history(self, action, remark=None):
        for rec in self:
            self.env['purchase.requisition.history'].create({
                'procurement_plan_id': rec.id,
                'user_id': self.env.user.id,
                'date': fields.Datetime.now(),
                'old_state': rec._fields['state'].convert_to_export(rec.state, rec),
                'new_state': action,
                'remark': remark or '',
            })

    def action_submit(self):
        if not self.line_ids:
            raise UserError(_("At least one line item is required to submit the Plan."))
        self._add_history("Submit")
        self.write({'state': 'submitted'})
        return True

    def action_approve_step1(self):
        self._add_history("First Approval")
        self.write({'state': 'in_approval'})
        return True

    def action_final_approve(self):
        self._add_history("Final Approval")
        self.write({'state': 'approved'})
        
        return True

    def action_reject(self):
        return {
            'name': 'Reject Plan',
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.requisition.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_id': self.id},
        }
    
    def action_return(self):
        return {
            'name': 'Return Plan',
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.requisition.return.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_id': self.id},
        }

    def action_cancel(self):
        BudgetLine = self.env['budget.distribution']
        self._add_history("Cancelled")
        self.write({'state': 'cancelled'})   
        if self._name == "procurement.plan":
                if not self.budget_approved:
                    BudgetLine.search([
                        ('procurement_plan_l1_id', 'in', self.line_ids.ids)
                    ]).unlink()
        return True
    
    def action_draft(self):
        self._add_history("Reset To Draft")
        self.write({'state': 'draft'})      
        return True
    
    
    
    @api.depends('sub_status_id', 'sub_status_id.status_type', 'sub_status_id.message')
    def _compute_cancel_message(self):
        for plan in self:
            if plan.sub_status_id and plan.sub_status_id.status_type == 'cancel':
                plan.cancel_message = plan.sub_status_id.message or ""
            else:
                plan.cancel_message = ""
    
    @api.onchange('line_ids')
    def _onchange_line_ids(self):
        for rec in self:
            if not rec.segment1:
                continue
            segment6_ids = rec.line_ids.mapped('segment6').ids
            projects = self.env['project.project'].search([
                ('department_id', '=', rec.segment1.id),
                ('account_id', 'in', segment6_ids),
            ]) if segment6_ids else self.env['project.project']
            project_map = {
                project.account_id.id: project
                for project in projects
            }
            for line in rec.line_ids:
                # A line that came from a budget combination is persistent - do
                # not re-derive it from the project (that would reset its
                # combination amount to the full estimate and overwrite its
                # source of fund every time any line is added/changed).
                if ('budget_combination_id' in line._fields
                        and line.budget_combination_id):
                    continue
                # Project found
                if line.segment6:
                    project = project_map.get(line.segment6.id)

                    if project:
                        estimated = project.cost_estimate_total
                        if project.type_of_project == 'multi_year' and rec.fiscal_year:
                            year_line = project.year_breakdown_ids.filtered(
                                lambda y: y.fiscal_year_id.id == rec.fiscal_year.id
                            )
                            if year_line:
                                estimated = year_line[0].amount
                        elif project.type_of_project == 'in_year':
                            estimated = project.financial_approval_inyear
                        line.update({
                            'segment3': project.x_plan4_id.id,
                            'segment4': project.x_plan5_id.id,
                            'segment5': project.x_plan6_id.id,
                            'budget_code_id': project.budget_code_id.id,
                            'estimated_amounts': estimated
                        })
                        continue
                # No project found → default the budget code from the
                # category, but keep a code the user already chose (the line's
                # own onchange updates it when the Sub-Category changes).
                if line.categ_id and not line.budget_code_id:
                    line.budget_code_id = line._category_budget_code() 