# models/budget_circular.py

from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
from lxml import etree
import json


# ── Shared get_views logic (mixin) ───────────────────────────────────────────
# Both BudgetCircular and BudgetCircularLine need the same segment handling.
# Define it once as a mixin so it's not copy-pasted.

class SegmentViewMixin(models.AbstractModel):
    _name = 'segment.view.mixin'
    _description = 'Segment Dynamic View Mixin'

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        # Build lookup: field_name → plan (only active/allowed plans)
        segment_plan_map = {}
        for plan in company_allowed_plans:
            seg = getattr(plan, 'segments', None)
            if seg and seg.startswith('segment'):
                segment_plan_map[seg] = plan

        # ── LIST / FORM ───────────────────────────────────────────────────────
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

            try:
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = segment_plan_map.get(field_name)

                if not plan:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set("string", plan.name or field_name.capitalize())

                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids

                restrict = f"('id','child_of',{allowed_ids})," if allowed_ids else ""
                tier_clause = "('tier_type_id.tier','=',1)," if field_name == 'segment1' else ""
                node.set(
                    "domain",
                    f"[{restrict}('plan_id','=',{plan.id}),"
                    f"{tier_clause}"
                    f"('block_entries','=',False)]"
                )

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        # ── SEARCH: remove inactive segments, rename active ones ──────────────
        search_meta = res['views'].get('search')
        if search_meta:
            arch_str = search_meta.get('arch')
            if arch_str:
                try:
                    arch = etree.fromstring(
                        arch_str if isinstance(arch_str, bytes)
                        else arch_str.encode('utf-8')
                    )
                except Exception:
                    arch = None

                if arch is not None:
                    # Search bar <field> nodes
                    for node in arch.xpath("//field"):
                        field_name = node.get("name")
                        if not field_name or not field_name.startswith("segment"):
                            continue
                        plan = segment_plan_map.get(field_name)
                        if not plan:
                            node.getparent().remove(node)
                        else:
                            node.set("string", plan.name or field_name.capitalize())

                    # Group By <filter> nodes
                    for node in arch.xpath("//filter"):
                        ctx_str = node.get("context", "")
                        if "group_by" not in ctx_str:
                            continue
                        try:
                            ctx = json.loads(ctx_str.replace("'", '"'))
                            group_by_field = ctx.get("group_by", "")
                        except Exception:
                            group_by_field = ""
                            for part in ctx_str.split("'"):
                                if part.startswith("segment"):
                                    group_by_field = part
                                    break

                        if not group_by_field.startswith("segment"):
                            continue

                        plan = segment_plan_map.get(group_by_field)
                        if not plan:
                            node.getparent().remove(node)
                        else:
                            node.set("string", plan.name or group_by_field.capitalize())

                    search_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res



class BudgetCircular(models.Model):
    _name = 'budget.circular'
    _description = 'Budget Circular'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'segment.view.mixin', "auth.document.mixin"]
    _rec_name = 'name'

    sequence = fields.Char(
        string='Reference',
        # required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    name = fields.Char(
        string='Name',
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )


    budget_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Budget Year',
        required=True
    )

    type = fields.Selection([
        ('recurrent', 'Recurrent'),
        ('capital', 'Capital')
    ], string='Type', required=True)

    general_instructions = fields.Html(string='General Instructions')


    revenue_line_ids = fields.One2many(
        'budget.circular.line',
        'circular_id',
        string='Revenue Targets',
        domain=[('ceiling_type_group', '=', 'revenue')],
    )

    expenditure_line_ids = fields.One2many(
        'budget.circular.line',
        'circular_id',
        string='Expenditure Ceilings',
        domain=[('ceiling_type_group', '=', 'expenditure')],
    )
    
    tier1_detail_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'budget_circular_id',
        string='Tier1 Details'
    )
    
    revenue_detail_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'budget_circular_id',
        string='Revenue Details',
        domain=[('ceiling_type_code', 'in', [
            'tax',
            'non_tax',
            'centrally_managed'
        ])]
    )
    
    expenditure_detail_ids = fields.One2many(
        'budget.ceiling.tier1.detail',
        'budget_circular_id',
        string='Expenditure Details',
        domain=[('ceiling_type_code', 'in', [
            'recurrent_expenditure',
            'capital_expenditure',
            'centrally_managed_expenses'
        ])]
    )
    
    
    
    line_ids_groups_json = fields.Char(compute='_compute_groups_json', store=False)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved')
    ], default='draft', tracking=True,string="Status")

    # Column groups for the tbip_header_group widget — defined once, shared across all records
    _LINE_COLS = [
        ["planned_amount", None, "planned_central_amount", None, "planned_local_amount", None],
        ["projected_amount_fy1", None, "projected_central_amount_fy1", None, "projected_local_amount_fy1", None],
        ["projected_amount_fy2", None, "projected_central_amount_fy2", None, "projected_local_amount_fy2", None],
    ]


    @api.model
    def _check_circular_approved(self, fiscal_year, circular_type):
        """Raise unless an approved circular of this type exists for the fiscal year."""
        if not fiscal_year:
            return
        circulars = self.sudo().search([
            ('budget_year_id', '=', fiscal_year.id),
            ('type', '=', circular_type),
        ])
        label = dict(self._fields['type'].selection).get(circular_type, circular_type)
        if not circulars:
            raise ValidationError(_(
                "No %(type)s Budget Circular exists for fiscal year %(year)s. "
                "Create and approve it before continuing.",
                type=label, year=fiscal_year.display_name))
        if not circulars.filtered(lambda c: c.state == 'approved'):
            raise ValidationError(_(
                "The %(type)s Budget Circular for fiscal year %(year)s is not approved yet.",
                type=label, year=fiscal_year.display_name))
    
    
    
    
    
    @api.depends('budget_year_id')
    def _compute_groups_json(self):
        for rec in self:
            fy = rec.budget_year_id
            year = None
            if fy:
                year = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)
            labels = [str(year), str(year + 1), str(year + 2)] if year else ["FY", "FY+1", "FY+2"]
            rec.line_ids_groups_json = json.dumps([
                {"label": lbl, "columns": cols}
                for lbl, cols in zip(labels, self._LINE_COLS)
            ])
            
    

 

    def _build_groups_json(self, col_defs, labels):
        year_idx = 0
        groups = []
        for entry in col_defs:
            if entry is None:
                groups.append({"label": "", "span": 1})
            else:
                groups.append({"label": labels[year_idx], "columns": entry})
                year_idx += 1
        return json.dumps(groups)


    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                btype = vals.get('type') or self.env.context.get('default_type')
                seq_code = 'budget.circular.%s' % btype if btype else 'budget.circular'
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or 'New'
        return super().create(vals_list)


    
    def _check_tier1_approved(self, ceiling_type_codes):
        """Raise if any tier1 detail for this circular's budget year and the
        given ceiling types belongs to a tier1 record that is not approved."""
        self.ensure_one()

        details = self.env['budget.ceiling.tier1.detail'].search([
            ('fiscal_year_id', '=', self.budget_year_id.id),
            ('ceiling_type_code', 'in', ceiling_type_codes),
        ])

        if not details:
            raise ValidationError(_(
                "No Tier 1 records found for fiscal year '%(year)s' "
                "and the selected ceiling type(s). Nothing to fetch.",
                year=self.budget_year_id.display_name,
            ))

        not_approved = details.filtered(
            lambda d: d.tier1_line_id.tier1_id.state != 'approved'
        )

        if not_approved:
            # Build a readable list of the offending ceiling-type / organization
            # combinations for the year.
            problems = set()
            for d in not_approved:
                type_label = dict(
                    d._fields['ceiling_type_code']._description_selection(self.env)
                ).get(d.ceiling_type_code, d.ceiling_type_code)
                org = d.segment1.display_name or _('Unknown Organization')
                problems.add((type_label, org))

            detail_lines = "\n".join(
                _("  • %(type)s — %(org)s", type=t, org=o)
                for t, o in sorted(problems)
            )
            raise ValidationError(_(
                "The following Tier 1 ceiling records for fiscal year "
                "'%(year)s' are not approved:\n\n%(lines)s\n\n"
                "Please approve them before fetching into the budget circular.",
                year=self.budget_year_id.display_name,
                lines=detail_lines,
            ))
            
    def action_fetch_revenue_from_tier1(self):

        revenue_types = [
            'tax',
            'non_tax',
            'centrally_managed',
            'recurrent_expenditure',
            'centrally_managed_expenses',
        ]

        for rec in self:

            # ── VALIDATION: the tier1 records for these ceiling types / year
            #    must be approved before they can be fetched into the circular ──
            rec._check_tier1_approved(revenue_types)

            # REMOVE OLD REVENUE RECORD LINKS
            old_records = self.env[
                'budget.ceiling.tier1.detail'
            ].search([
                ('budget_circular_id', '=', rec.id),
                ('ceiling_type_code', 'in', revenue_types)
            ])

            old_records.write({
                'budget_circular_id': False
            })

            # FETCH NEW RECORDS
            revenue_records = self.env[
                'budget.ceiling.tier1.detail'
            ].search([
                ('fiscal_year_id', '=', rec.budget_year_id.id),
                ('ceiling_type_code', 'in', revenue_types)
            ])
            

            revenue_records.write({
                'budget_circular_id': rec.id
            })


    def action_fetch_expenditure_from_tier1(self):
        for rec in self:
            if rec.type == 'capital':
                expenditure_types = ['capital_expenditure']
            else:
                expenditure_types = ['recurrent_expenditure', 'centrally_managed_expenses']
    
            rec._check_tier1_approved(expenditure_types)
    
            self.env['budget.ceiling.tier1.detail'].search([
                ('budget_circular_id', '=', rec.id),
                ('ceiling_type_code', 'in', expenditure_types),
            ]).write({'budget_circular_id': False})
    
            self.env['budget.ceiling.tier1.detail'].search([
                ('fiscal_year_id', '=', rec.budget_year_id.id),
                ('ceiling_type_code', 'in', expenditure_types),
            ]).write({'budget_circular_id': rec.id})
    
    def action_notify_ordinators(self):
        self.ensure_one()
        # Group orgs by ordinator: {user: recordset of segment1 orgs}
        ordinator_to_orgs = {}
        for line in self.revenue_detail_ids | self.expenditure_detail_ids:
            org = line.segment1
            if not org:
                continue
            ordinator = getattr(org, 'ordinator_id', False)
            if not ordinator:
                continue
            ordinator_to_orgs.setdefault(ordinator, self.env['account.analytic.account'])
            ordinator_to_orgs[ordinator] |= org

        if not ordinator_to_orgs:
            raise UserError(_("No ordinators found on the organizations in the revenue/expenditure lines."))

        report = self.env.ref('tbip_budget_circular_pdf_report.action_budget_circular_pdf_report')

        for ordinator, org_set in ordinator_to_orgs.items():
            report_ctx = report.with_context(filter_segment1_ids=tuple(org_set.ids))
            pdf_content, _ct = report_ctx._render_qweb_pdf(report_ctx.report_name, self.ids)
            attachment = self.env['ir.attachment'].create({
                'name': "Budget Circular.pdf",
                'type': 'binary',
                'raw': pdf_content,
                'res_model': self._name,
                'res_id': self.id,
                'mimetype': 'application/pdf',
            })
            self.message_notify(
                partner_ids=ordinator.partner_id.ids,
                body=_(
                    "You have been notified regarding the Budget Circular. "
                    ),
                subject=_("Budget Circular Notification - %s") % (self.name or ''),
                attachment_ids=[attachment.id],
            )

        ordinator_names = ', '.join(ordinator.name for ordinator in ordinator_to_orgs)
        self.message_post(
            body=_("Notification sent to Ordinator(s): %s") % ordinator_names,
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Notification sent"),
                'message': _("Notified %s ordinator(s).") % len(ordinator_to_orgs),
                'type': 'success',
                'sticky': False,
            }
        }

    def write(self, vals):
        to_notify = self.browse()
        if vals.get('state') == 'approved':
            to_notify = self.filtered(lambda r: r.state != 'approved')

        res = super().write(vals)

        for rec in to_notify:
            try:
                with self.env.cr.savepoint():
                    rec.with_context(auto_notify=True).sudo().action_notify_ordinators()
            except Exception as e:
                rec.message_post(body=_("Ordinator notification failed: %s") % e)
        return res
# ── Single child model replacing the two separate line models ─────────────────

class BudgetCircularLine(models.Model):
    _name = 'budget.circular.line'
    _description = 'Budget Circular Line'
    _inherit = ['segment.view.mixin']

    circular_id = fields.Many2one(
        'budget.circular',
        string='Budget Circular',
        required=True,
        ondelete='cascade'
    )

    ceiling_type_group = fields.Selection([
        ('revenue', 'Revenue'),
        ('expenditure', 'Expenditure'),
    ], string='Group')

    tier1_detail_id = fields.Many2one(
        'budget.ceiling.tier1.detail',
        string='Tier1 Detail',
        
    )

    tier1_line_id = fields.Many2one(
        'budget.ceiling.tier1.line',
        string='Tier1 Line',
        compute='_compute_tier1_line_id',
        store=True
    )

    ceiling_type = fields.Selection([
        # Revenue
        ('tax', 'Tax'),
        ('non_tax', 'Non-Tax'),
        ('centrally_managed', 'Centrally Managed Revenue'),
        # Expenditure
        ('recurrent_expenditure', 'Recurrent Expenditure'),
        ('capital_expenditure', 'Capital Expenditure'),
        ('centrally_managed_expenses', 'Centrally Managed Expenses'),
    ], string='Ceiling Type', required=True)

    # Segments — get_views() from the mixin hides/renames dynamically
    segment1  = fields.Many2one('account.analytic.account', string='Segment1')
    segment2  = fields.Many2one('account.analytic.account', string='Segment2')
    segment3  = fields.Many2one('account.analytic.account', string='Segment3')
    segment4  = fields.Many2one('account.analytic.account', string='Segment4')
    segment5  = fields.Many2one('account.analytic.account', string='Segment5')
    segment6  = fields.Many2one('account.analytic.account', string='Segment6')
    segment7  = fields.Many2one('account.analytic.account', string='Segment7')
    segment8  = fields.Many2one('account.analytic.account', string='Segment8')
    segment9  = fields.Many2one('account.analytic.account', string='Segment9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment10')

    proposed_amount = fields.Monetary(string='Proposed Amount')

    company_id = fields.Many2one(
        related='circular_id.budget_year_id.company_id',
        store=True,
        readonly=True
    )

    currency_id = fields.Many2one(
        related='company_id.currency_id',
        readonly=True
    )
    
    planned_amount = fields.Monetary(string="Planned")
    planned_central_amount = fields.Monetary(string="Central")
    planned_local_amount = fields.Monetary(string="Local")

    projected_amount_fy1 = fields.Monetary(string="Projected FY+1")
    projected_central_amount_fy1 = fields.Monetary(string="Central FY+1")
    projected_local_amount_fy1 = fields.Monetary(string="Local FY+1")

    projected_amount_fy2 = fields.Monetary(string="Projected FY+2")
    projected_central_amount_fy2 = fields.Monetary(string="Central FY+2")
    projected_local_amount_fy2 = fields.Monetary(string="Local FY+2")
    
    detail_ids = fields.One2many(
    'budget.circular.detail',
    'circular_line_id',
    string='Details'
    )
    
    
    
    detail_general_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'general'),
            ('year_type', '=', 'current')
        ]
    )
    
    detail_central_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'central'),
            ('year_type', '=', 'current')
        ]
    )
    
    detail_local_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'local'),
            ('year_type', '=', 'current')
        ]
    )
    
    detail_general_fy1_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'general'),
            ('year_type', '=', 'plus_1')
        ]
    )
    
    detail_central_fy1_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'central'),
            ('year_type', '=', 'plus_1')
        ]
    )
    
    detail_local_fy1_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'local'),
            ('year_type', '=', 'plus_1')
        ]
    )
    
    detail_general_fy2_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'general'),
            ('year_type', '=', 'plus_2')
        ]
    )
    
    detail_central_fy2_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'central'),
            ('year_type', '=', 'plus_2')
        ]
    )
    
    detail_local_fy2_ids = fields.One2many(
        'budget.circular.detail',
        'circular_line_id',
        domain=[
            ('detail_type', '=', 'local'),
            ('year_type', '=', 'plus_2')
        ]
    )

    @api.depends('tier1_detail_id')
    def _compute_tier1_line_id(self):
        for rec in self:
            rec.tier1_line_id = rec.tier1_detail_id.tier1_line_id if rec.tier1_detail_id else False

    # @api.onchange('tier1_detail_id')
    # def _onchange_tier1_detail_id(self):
    #     REVENUE_TYPES = {'tax', 'non_tax', 'centrally_managed','centrally_managed_expenses','recurrent_expenditure'}

    #     for rec in self:
    #         detail = rec.tier1_detail_id

    #         if not detail:
    #             # Clear derived fields when detail is unset
    #             rec.ceiling_type = False
    #             rec.segment1  = False
    #             rec.segment2  = False
    #             rec.segment3  = False
    #             rec.segment4  = False
    #             rec.segment5  = False
    #             rec.segment6  = False
    #             rec.segment7  = False
    #             rec.segment8  = False
    #             rec.segment9  = False
    #             rec.segment10 = False
    #             rec.proposed_amount = 0.0
    #             continue

    #         rec.ceiling_type = detail.ceiling_type
    #         rec.ceiling_type_group = (
    #             'revenue' if detail.ceiling_type in REVENUE_TYPES else 'expenditure'
    #         )
    #         # segment1 fix: original code incorrectly used 'organization_id'
    #         rec.segment1  = detail.segment1
    #         rec.segment2  = detail.segment2
    #         rec.segment3  = detail.segment3
    #         rec.segment4  = detail.segment4
    #         rec.segment5  = detail.segment5
    #         rec.segment6  = detail.segment6
    #         rec.segment7  = detail.segment7
    #         rec.segment8  = detail.segment8
    #         rec.segment9  = detail.segment9
    #         rec.segment10 = detail.segment10
    #         rec.proposed_amount = detail.planned_amount
            
            
            
            
    
    def _open_detail_view(self, detail_type, year_type):
        self.ensure_one()
    
        action_map = {
            ('general', 'current'): 'tbip_budget_control.action_budget_circular_general_current',
            ('central', 'current'): 'tbip_budget_control.action_budget_circular_central_current',
            ('local', 'current'): 'tbip_budget_control.action_budget_circular_local_current',
    
            ('general', 'plus_1'): 'tbip_budget_control.action_budget_circular_general_fy1',
            ('central', 'plus_1'): 'tbip_budget_control.action_budget_circular_central_fy1',
            ('local', 'plus_1'): 'tbip_budget_control.action_budget_circular_local_fy1',
    
            ('general', 'plus_2'): 'tbip_budget_control.action_budget_circular_general_fy2',
            ('central', 'plus_2'): 'tbip_budget_control.action_budget_circular_central_fy2',
            ('local', 'plus_2'): 'tbip_budget_control.action_budget_circular_local_fy2',
        }
    
        action = self.env.ref(
            action_map[(detail_type, year_type)]
        ).read()[0]
    
        action['res_id'] = self.id
    
        action['context'] = {
            'default_circular_line_id': self.id,
            'default_detail_type': detail_type,
            'default_year_type': year_type,
        }
    
        return action
    
    
    # =====================
    # CURRENT FY
    # =====================
    
    def action_open_general_details(self):
        return self._open_detail_view('general', 'current')
    
    def action_open_central_details(self):
        return self._open_detail_view('central', 'current')
    
    def action_open_local_details(self):
        return self._open_detail_view('local', 'current')
    
    
    # =====================
    # FY + 1
    # =====================
    
    def action_open_general_details_fy1(self):
        return self._open_detail_view('general', 'plus_1')
    
    def action_open_central_details_fy1(self):
        return self._open_detail_view('central', 'plus_1')
    
    def action_open_local_details_fy1(self):
        return self._open_detail_view('local', 'plus_1')
    
    
    # =====================
    # FY + 2
    # =====================
    
    def action_open_general_details_fy2(self):
        return self._open_detail_view('general', 'plus_2')
    
    def action_open_central_details_fy2(self):
        return self._open_detail_view('central', 'plus_2')
    
    def action_open_local_details_fy2(self):
        return self._open_detail_view('local', 'plus_2')
    
    


    # def action_fetch_details(self):
    #     self.ensure_one()
    #
    #     self.detail_ids.unlink()
    #
    #     if not self.circular_id or not self.circular_id.budget_year_id:
    #         raise UserError(_("Budget Year is missing."))
    #
    #     print("----------------------------------ceiling_type", self.ceiling_type)
    #
    #     if not self.ceiling_type:
    #         raise UserError(_("Ceiling Type is missing."))
    #
    #     account_lines = self.env['budget.ceiling.tier1.detail.account'].search([
    #         (
    #             'detail_id.tier1_line_id.tier1_id.fiscal_year_id',
    #             '=',
    #             self.circular_id.budget_year_id.id
    #         ),
    #         ('budget_ceiling_type_id.type', '=', self.ceiling_type),
    #     ])
    #
    #     print("----------------------------------account_lines", account_lines)
    #
    #     if not account_lines:
    #         raise UserError(_("No matching Tier1 Detail Accounts found."))
    #
    #     vals_list = []
    #
    #     for line in account_lines:
    #
    #         detail = line.detail_id
    #
    #         vals_list.append({
    #             'circular_line_id': self.id,
    #
    #             'detail_type': detail.detail_type,
    #             'year_type': detail.year_type,
    #
    #             'segment1': detail.segment1.id or False,
    #             'segment2': detail.segment2.id or False,
    #             'segment3': detail.segment3.id or False,
    #             'segment4': detail.segment4.id or False,
    #             'segment5': detail.segment5.id or False,
    #             'segment6': detail.segment6.id or False,
    #             'segment7': detail.segment7.id or False,
    #             'segment8': detail.segment8.id or False,
    #             'segment9': detail.segment9.id or False,
    #             'segment10': detail.segment10.id or False,
    #
    #             'account_id': line.account_id.id,
    #             'proposed_amount': line.planned_amount or 0.0,
    #         })
    #
    #     if vals_list:
    #         self.env['budget.circular.detail'].create(vals_list)
    #
    #     return True
    
    
    def action_fetch_details(self):
        self.ensure_one()
    
        detail_type = self.env.context.get('detail_type')
        year_type = self.env.context.get('year_type')
    
        # if not detail_type or not year_type:
        #     raise UserError(_("Missing detail type or year type in context."))
    
        # Delete only matching records
        existing_details = self.detail_ids.filtered(
            lambda d:
                d.detail_type == detail_type and
                d.year_type == year_type
        )
    
        existing_details.unlink()
    
        if not self.circular_id or not self.circular_id.budget_year_id:
            raise UserError(_("Budget Year is missing."))
    
        if not self.ceiling_type:
            raise UserError(_("Ceiling Type is missing."))
    
        account_lines = self.env['budget.ceiling.tier1.detail.account'].search([
            (
                'detail_id.tier1_line_id.tier1_id.fiscal_year_id',
                '=',
                self.circular_id.budget_year_id.id
            ),
            ('budget_ceiling_type_id.type', '=', self.ceiling_type),
    
            ('detail_id.detail_type', '=', detail_type),
            ('detail_id.year_type', '=', year_type),
        ])
    
        if not account_lines:
            raise UserError(_("No matching Tier1 Detail Accounts found."))
    
        vals_list = []
    
        for line in account_lines:
    
            detail = line.detail_id
    
            vals_list.append({
                'circular_line_id': self.id,   
                'detail_type': detail.detail_type,
                'year_type': detail.year_type, 
                'segment1': detail.segment1.id or False,
                'segment2': detail.segment2.id or False,
                'segment3': detail.segment3.id or False,
                'segment4': detail.segment4.id or False,
                'segment5': detail.segment5.id or False,
                'segment6': detail.segment6.id or False,
                'segment7': detail.segment7.id or False,
                'segment8': detail.segment8.id or False,
                'segment9': detail.segment9.id or False,
                'segment10': detail.segment10.id or False,
    
                'account_id': line.account_id.id,
                'proposed_amount': line.planned_amount or 0.0,
            })
    
        if vals_list:
            self.env['budget.circular.detail'].create(vals_list)
    
        return True
    
    
            
        
    




class BudgetCircularDetail(models.Model):
    _name = 'budget.circular.detail'
    _description = 'Budget Circular Detail'
    _inherit = ['segment.view.mixin']

    circular_line_id = fields.Many2one(
        'budget.circular.line',
        required=True,
        ondelete='cascade'
    )

    year_type = fields.Selection([
        ('current', 'Current FY'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
    ], default=lambda self: self.env.context.get('default_year_type'))

    detail_type = fields.Selection([
        ('general', 'General'),
        ('central', 'Central'),
        ('local', 'Local'),
    ], default=lambda self: self.env.context.get('default_detail_type'))

    # Segments
    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True}
    )

    proposed_amount = fields.Monetary(
        string='Proposed Amount'
    )

    company_id = fields.Many2one(
        related='circular_line_id.company_id',
        store=True,
        readonly=True
    )

    currency_id = fields.Many2one(
        related='company_id.currency_id',
        readonly=True
    )