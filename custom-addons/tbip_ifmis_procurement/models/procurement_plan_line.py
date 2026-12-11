from odoo import models, fields, api,_
from lxml import etree
import ast
import json
import logging
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


def latest_approved_revision(dist_lines):
    """Keep only the lines of the newest *approved* revision of each budget
    distribution. Revising archives the approved version at once and the new
    copy starts in draft, so: normally that is the active version; while a
    revision is pending (or was cancelled) it is the archived previous one.
    Older approved revisions are never counted again."""
    best = {}
    for dist in dist_lines.mapped('distribution_id'):
        family = (dist['x_unrevisioned_name'] if 'x_unrevisioned_name' in dist._fields else False) or dist.name
        number = dist['x_revision_number'] if 'x_revision_number' in dist._fields else 0
        if family not in best or (number or 0) > best[family][0]:
            best[family] = (number or 0, dist.id)
    keep = {dist_id for _n, dist_id in best.values()}
    return dist_lines.filtered(lambda l: l.distribution_id.id in keep)


def segment_no_create(node):
    """Segment pickers choose existing analytic accounts only (no Create...)."""
    try:
        opts = ast.literal_eval(node.get('options') or '{}')
    except (ValueError, SyntaxError):
        opts = {}
    opts.update({'no_create': True, 'no_create_edit': True, 'no_quick_create': True})
    node.set('options', repr(opts))



class ProcurementPlanLine(models.Model):
    _name = "procurement.plan.line"
    _description = "Procurement Plan Line"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "procurement_plan_item_id"

    plan_id = fields.Many2one("procurement.plan", string="Procurement Plan", ondelete="cascade")
    active = fields.Boolean(string="Active", default=True, copy=False,
        help="Unchecked when a line is removed from an already-approved plan; "
             "the line is archived (kept for audit) instead of deleted (SCM.P01.3.9).")
    sno = fields.Integer(string="SL.No")
    sequence = fields.Integer(string="Sequence", default=1)

    category = fields.Selection(
        selection=[
            ('consu', 'Goods'),
            ('service', 'Service'),
            ('works', 'Works'),
        ],
        string="Category"
    )
    categ_id = fields.Many2one(
    "product.category",
    string="Sub-Category",
)
    product_detail_ids = fields.One2many(
        "procurement.plan.product.detail",
        "line_id",
        string="Details"
    )
    product_id = fields.Many2one("product.product", string="Item", tracking=True)
    description = fields.Text(string="Description")
    uom_id = fields.Many2one("uom.uom", string="Unit of Measure",  readonly=True)
    qty = fields.Float(string="Quantity", default=1.0, tracking=True)
    currency_id = fields.Many2one("res.currency", string="Currency",
                    default=lambda self: self.env.company.currency_id.id)
    currency_field="currency_id",
    price_unit = fields.Monetary( string="Est. Unit Price",
       								tracking=True,currency_field='currency_id' )
    estimated_amounts = fields.Monetary(
        string="Est. Amount",
        currency_field="currency_id",
        help="Amount before budget approval",
        store=True
    )
    is_carried_over = fields.Boolean(
        string='Carried Over from Revision',
        default=False,
    )

    # ── Carry-forward from the previous year's plan (SCM) ────────────────
    # Distinct from is_carried_over above, which marks a line brought across
    # by a revision WITHIN the same year and renders it read-only. A line
    # carried forward from last year stays fully editable: the officer is
    # meant to adjust or delete it before submitting.
    is_carried_forward = fields.Boolean(
        string='Carried Forward',
        default=False,
        # Kept on a revision of the plan, so the source line stays blocked.
        copy=True,
        readonly=True,
        help="Pulled from the previous financial year's approved plan "
             "because it was not executed. Edit or delete it like any other "
             "line; deleting it releases the previous year's line.",
    )
    carried_from_line_id = fields.Many2one(
        'procurement.plan.line',
        string='Carried Forward From',
        readonly=True,
        copy=True,
        index=True,
        ondelete='set null',
        help="The previous year's plan line this one continues. While this "
             "line is on a live plan, the previous year's line is blocked for "
             "purchase orders and contracts.",
    )
    # The other side: a previous-year line picked into next year's plan is
    # blocked. Worked out from the live claims (see _carry_forward_claims), not
    # stored, so deleting the picked line or cancelling next year's plan
    # releases it with no extra step.
    carried_to_line_id = fields.Many2one(
        'procurement.plan.line',
        string='Carried Forward To',
        compute='_compute_carried_to',
        help="The next year's plan line this line was carried forward to. "
             "While it is set, this line cannot be used on a purchase order "
             "or contract.",
    )
    carried_to_plan_id = fields.Many2one(
        'procurement.plan',
        string='Carried Fwd To',
        compute='_compute_carried_to',
    )
    is_carried_to_next_year = fields.Boolean(
        string='Blocked (Carried Forward)',
        compute='_compute_carried_to',
        search='_search_is_carried_to_next_year',
    )

    # ── Revision lineage (SCM.P01.2.2 / P01.2.8 / P01.3.10) ──────────────
    # The line of the previous version this one was revised from. Set when a
    # revision is created; a line without one was added in the revision.
    origin_line_id = fields.Many2one(
        'procurement.plan.line',
        string='Revised From',
        readonly=True,
        copy=False,
        ondelete='set null',
        help="The line of the previous plan version this line was revised "
             "from. Empty for lines added in this version.",
    )
    previous_estimated_amount = fields.Monetary(
        string='Previous Est. Amount',
        related='origin_line_id.estimated_amounts',
        currency_field='currency_id',
        help="Est. Amount on the previous plan version, kept for comparison.",
    )
    committed_amount = fields.Monetary(
        string='Committed Amount',
        currency_field='currency_id',
        compute='_compute_pending_amount',
        help="Value already on purchase orders for this line. Every order "
             "state except Cancelled counts, so an order still in progress "
             "is never planned a second time.",
    )
    pending_amount = fields.Monetary(
        string='Pending Amount',
        currency_field='currency_id',
        compute='_compute_pending_amount',
        help="Estimated amount less whatever is already committed on "
             "purchase orders. This is what carries into the next year.",
    )

    @api.depends('estimated_amounts')
    def _compute_pending_amount(self):
        """How much of this line was never spent.

        The plan is tracked by value, not by quantity, so the pending figure is
        money. Committed counts every order on this line and on the earlier
        versions it was revised from: orders raised before a revision still
        point at the old line.
        """
        for rec in self:
            committed = rec._committed_on_version_chain() if rec._origin.id else 0.0
            rec.committed_amount = committed
            rec.pending_amount = max(
                (rec.estimated_amounts or 0.0) - committed, 0.0)

    def _version_chain(self):
        """This line and every earlier version it was revised from."""
        self.ensure_one()
        chain = self.browse()
        line = self._origin if self._origin else self
        while line and line not in chain:
            chain |= line
            line = line.origin_line_id
        return chain

    def _committed_on_version_chain(self):
        """Value on purchase orders / contracts (not cancelled) for this line
        and every earlier version it was revised from (origin_line_id). A
        revised line is a new record, while the orders still point at the
        line they were raised against. In company currency (LAK) when the
        purchase side provides it, like the plan's Est. Amount."""
        self.ensure_one()
        POLine = self.env.get('purchase.order.line')
        if POLine is None or 'procurement_plan_line_id' not in POLine._fields:
            return 0.0
        ids = [i for i in self._version_chain().ids if isinstance(i, int)]
        if not ids:
            return 0.0
        po_lines = POLine.sudo().search([
            ('procurement_plan_line_id', 'in', ids),
            ('order_id.state', '!=', 'cancel'),
        ])
        amount_field = ('price_total_company'
                        if 'price_total_company' in POLine._fields else 'price_total')
        return sum(po_lines.mapped(amount_field))

    # ── Carry-forward block (CRP2-T06-12) ────────────────────────────────
    @api.model
    def _carry_forward_claims(self):
        """{previous-year line id: the next-year line holding it}.

        A claim is a carried-forward line that is still on a live plan: line
        active, plan not archived (an archived plan is an old version kept by
        a revision) and not cancelled. The block follows the previous year's
        line through its own revisions, so a line revised after it was picked
        is still blocked.
        """
        Line = self.sudo().with_context(active_test=False)
        claims = Line.search([
            ('carried_from_line_id', '!=', False),
            ('active', '=', True),
            ('plan_id.active', '=', True),
            ('plan_id.state', '!=', 'cancel'),
        ], order='id')
        result = {}
        for claim in claims:
            result[claim.carried_from_line_id.id] = claim
        frontier = set(result)
        while frontier:
            newer = Line.search([('origin_line_id', 'in', list(frontier))])
            frontier = set()
            for line in newer:
                if line.id not in result:
                    result[line.id] = result[line.origin_line_id.id]
                    frontier.add(line.id)
        return result

    def _compute_carried_to(self):
        claims = self._carry_forward_claims() if self else {}
        for rec in self:
            claim = claims.get(rec._origin.id) if isinstance(rec._origin.id, int) else False
            rec.carried_to_line_id = claim.id if claim else False
            rec.carried_to_plan_id = claim.plan_id.id if claim else False
            rec.is_carried_to_next_year = bool(claim)

    def _search_is_carried_to_next_year(self, operator, value):
        if operator not in ('=', '!='):
            raise UserError(_("Unsupported search on Blocked (Carried Forward)."))
        blocked = list(self._carry_forward_claims())
        positive = (operator == '=') == bool(value)
        return [('id', 'in' if positive else 'not in', blocked)]

    def _check_not_carried_forward(self, vals):
        """A line carried forward to next year's plan cannot take new
        purchase orders / contracts. It is still listed when picking a plan
        line, so users can see it and ask for it to be released (removed from
        next year's draft) if it is needed this year. The purchase side writes po_amount on the
        plan line whenever an order line is saved, so a rise in it means a new
        order against the line."""
        if 'po_amount' not in vals or self.env.context.get('skip_carry_forward_check'):
            return
        new_amount = vals.get('po_amount') or 0.0
        blocked = self.filtered('is_carried_to_next_year')
        for rec in blocked:
            currency = rec.currency_id or self.env.company.currency_id
            if currency.compare_amounts(new_amount, rec.po_amount or 0.0) > 0:
                raise UserError(_(
                    "Line \"%(line)s\" was carried forward to %(plan)s (%(fy)s), so it "
                    "can no longer be used for a purchase order or contract in this "
                    "year. To use it here, first remove it from %(plan)s.",
                    line=rec.display_name,
                    plan=rec.carried_to_plan_id.display_name,
                    fy=rec.carried_to_plan_id.fiscal_year.display_name or ''))

    def _check_estimate_not_below_committed(self):
        """APP business rule (CRP1 review, Section 11 #9): an amendment may
        adjust the unutilised balance, but the line cannot go below what is
        already committed, contracted or spent under it.

        Run from write() only, when the Est. Amount is changed: a revision
        copying the plan creates its lines with the old figures and must not
        be blocked (see 18.0.0.0.89)."""
        for rec in self:
            committed = rec._committed_on_version_chain()
            currency = rec.currency_id or self.env.company.currency_id
            if committed and currency.compare_amounts(rec.estimated_amounts or 0.0, committed) < 0:
                raise ValidationError(_(
                    "Line \"%(line)s\": the Est. Amount (%(est)s) cannot be lower than "
                    "the amount already committed on purchase orders / contracts "
                    "(%(committed)s).",
                    line=rec.display_name,
                    est='{:,.2f}'.format(rec.estimated_amounts or 0.0),
                    committed='{:,.2f}'.format(committed)))
    is_updated = fields.Boolean(
        string='Project Updated',
        default=False,
        copy=False,
        help="Set when the linked project's segments/amount changed and this "
             "line needs to be refreshed.",
    )
    # Project Code: the project.project this line is for. Lists only approved
    # projects of the line's organization; the dropdown "Create" opens the normal
    # project creation flow (the ad-hoc case). Selecting it fills the Project
    # Segment (segment6) and the other segments. Replaces the old Ad Hoc Project
    # field in the UI.
    project_ref_id = fields.Many2one(
        'project.project',
        string='Source Project',
        copy=False,
        help="Approved project this line is for. Use Create to register a new "
             "(ad-hoc) project - it becomes selectable here once approved. "
             "Fills the Project Segment and the other segments.",
    )
    project_ref_domain = fields.Char(compute='_compute_project_ref_domain')
    # Deprecated - kept for backward compatibility; replaced by project_ref_id.
    adhoc_project_id = fields.Many2one(
        'project.project',
        string='Ad Hoc Project',
        copy=False,
    )
    adhoc_project_state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending', 'Pending'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='Ad Hoc Status',
        compute='_compute_adhoc_project_state',
        store=False,
    )

    adhoc_project_domain = fields.Char(compute='_compute_adhoc_project_domain')


    mon1 = fields.Float(string='Mon-1')
    mon2 = fields.Float(string='Mon-2')
    mon3 = fields.Float(string='Mon-3')
    mon4 = fields.Float(string='Mon-4')
    mon5 = fields.Float(string='Mon-5')
    mon6 = fields.Float(string='Mon-6')
    mon7 = fields.Float(string='Mon-7')
    mon8 = fields.Float(string='Mon-8')
    mon9 = fields.Float(string='Mon-9')
    mon10 = fields.Float(string='Mon-10')
    mon11 = fields.Float(string='Mon-11')
    mon12 = fields.Float(string='Mon-12')
    total = fields.Monetary(string="Total", compute="_compute_total", store=True)
    coa_segment = fields.Char(string="COA Segment")
    required_by = fields.Date(string="Required By")
    responsible_id = fields.Many2one("res.users", string="Responsible")
    consolidated_from_ids = fields.Many2many(
                                "procurement.plan.line",
                                "proc_plan_line_consolidation_rel",
                                "consolidated_line_id",
                                "source_line_id",
                                string="Consolidated From",
                                ondelete='cascade'
                            )
    product_domain = fields.Char(string="Product Domain", compute="_compute_product_domain")
    segment1 = fields.Many2one('account.analytic.account', string="Organization")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")
    readonly_fields = fields.Boolean(
        related="plan_id.readonly_fields",
        store=False
    )
    budget_code_id = fields.Many2one('account.account', string="Budget Code",
                                     domain="[('system_defined', '=', False), "
                                     "('account_type', 'in', ['expense', 'asset_fixed', 'asset_current', 'asset_non_current'])]")
    approved_budget_amount = fields.Monetary(string="Approved Amount", currency_field="currency_id",help="Amount after budget approval")
    product_approved_ids=fields.One2many('procurement.plan.product.approved','plan_line_id')
    budget_approved = fields.Boolean(related="plan_id.budget_approved",store=False)
    procurement_plan_item_id=fields.Char(string="Procurement Plan Item ID",copy=False)
    is_readonly=fields.Boolean(related="plan_id.is_readonly")
    po_amount = fields.Monetary(
        string="Purchase Amount",
        currency_field="currency_id",
        store=True)
    remaining_balance = fields.Monetary(
        string="Remaining Balance",
        currency_field="currency_id",
        store=True)
    available_budget_amount = fields.Monetary(
        string="Approved Budget",
        currency_field="currency_id",
        store=True, copy=False,
        help="Approved budget for this line's combination, fetched from the "
             "approved budget distribution (Fetch Budget).")

    def _fetch_available_budget(self):
        """Fetch the approved budget for this line from the approved T1 budget
        distribution. The budget is distributed at the detailed (L2) level, so
        when the line has L2 detail rows we match each detail's own segments +
        Budget Code and sum the distinct matched distribution lines up to the L1
        line ("if they set L2 -> do L2 and sum to L1; if not -> use L1"). When
        there are no L2 rows we fall back to the L1 line's own segments. The
        match requires the Budget Code and ALL of the line's set segments to be
        present on the distribution line (position-independent, any slot)."""

        def _segs(line):
            return {line['segment%d' % i].id
                    for i in range(1, 11) if line['segment%d' % i]}

        for rec in self:
            rec.available_budget_amount = 0.0
            if 'budget.distribution.t1.line' not in rec.env:
                continue
            fy = rec.plan_id.fiscal_year
            if not fy:
                continue
            # sudo: the distribution belongs to the Tier 1 ministry, which a
            # department (Tier 2) user cannot read; only the amount is used.
            Line = rec.env['budget.distribution.t1.line'].sudo()

            # L2-driven match: the budget lives at the detail level.
            details = rec.product_detail_ids.filtered(
                lambda d: d.budget_code_id and _segs(d))
            if details:
                matched = Line.browse()
                for d in details:
                    cands = Line.search([
                        ('account_id', '=', d.budget_code_id.id),
                        ('distribution_id.fiscal_year_id', '=', fy.id),
                        ('distribution_id.state', '=', 'approved'),
                    ])
                    cands = latest_approved_revision(cands)
                    req = _segs(d)
                    dmatch = cands.filtered(lambda l: req == _segs(l))
                    _logger.info(
                        "[PLAN-BUDGET] line=%s L2=%s code=%s req=%s "
                        "candidates=%s -> matched=%s",
                        rec.id, d.id, d.budget_code_id.id, req,
                        {l.id: _segs(l) for l in cands}, dmatch.ids)
                    matched |= dmatch
                rec.available_budget_amount = sum(
                    matched.mapped('approved_budget'))
                _logger.info("[PLAN-BUDGET] line=%s (L2 sum) -> approved=%s",
                             rec.id, rec.available_budget_amount)
                continue

            # No L2 rows: match on the L1 line's own segments.
            if not rec.budget_code_id or not _segs(rec):
                continue
            candidates = Line.search([
                ('account_id', '=', rec.budget_code_id.id),
                ('distribution_id.fiscal_year_id', '=', fy.id),
                ('distribution_id.state', '=', 'approved'),
            ])
            candidates = latest_approved_revision(candidates)
            required_ids = _segs(rec)
            _logger.info(
                "[PLAN-BUDGET] line=%s (L1) fy=%s code=%s required=%s "
                "candidates=%s",
                rec.id, fy.id, rec.budget_code_id.id, required_ids,
                {l.id: _segs(l) for l in candidates})
            matching = candidates.filtered(
                lambda l: required_ids == _segs(l))
            best = matching.sorted(
                key=lambda l: l.approved_budget or 0.0, reverse=True)[:1]
            rec.available_budget_amount = best.approved_budget if best else 0.0
            _logger.info("[PLAN-BUDGET] line=%s (L1) -> matched=%s approved=%s",
                         rec.id, best.id, rec.available_budget_amount)


    def _budget_match_hint(self):
        """Why a line found no approved budget, in words the user can act on:
        the closest approved budget line for the same Budget Code and
        Organization and which segments differ from it."""
        self.ensure_one()
        if not self.budget_code_id:
            return _("no Budget Code")
        fy = self.plan_id.fiscal_year
        if not fy or 'budget.distribution.t1.line' not in self.env:
            return _("no fiscal year")
        segs = lambda l: {l['segment%d' % i] for i in range(1, 11) if l['segment%d' % i]}
        mine = segs(self)
        cands = self.env['budget.distribution.t1.line'].sudo().search([
            ('account_id', '=', self.budget_code_id.id),
            ('distribution_id.fiscal_year_id', '=', fy.id),
            ('distribution_id.state', '=', 'approved'),
        ])
        cands = latest_approved_revision(cands)
        if self.segment1:
            cands = cands.filtered(lambda l: self.segment1 in segs(l))
        if not cands:
            return _("no approved budget for %(code)s in %(fy)s for this organization",
                     code=self.budget_code_id.code, fy=fy.name)
        best = min(cands, key=lambda l: len(mine ^ segs(l)))
        label = lambda a: "%s: %s" % (a.plan_id.name or _("Segment"), a.name)
        add = [label(a) for a in segs(best) - mine]
        drop = [label(a) for a in mine - segs(best)]
        parts = []
        if add:
            parts.append(_("add %(segments)s", segments=", ".join(add)))
        if drop:
            parts.append(_("remove %(segments)s", segments=", ".join(drop)))
        return _("budget %(code)s exists (%(amt)s) - %(fix)s", code=self.budget_code_id.code,
                 amt='{:,.2f}'.format(best.approved_budget or 0.0),
                 fix="; ".join(parts) or _("check the segments"))
    
    @api.constrains('category', 'categ_id',
                'segment1','segment2','segment3','segment4','segment5',
                'segment6','segment7','segment8','segment9','segment10')
    def _check_unique_category_categ_combination(self):
        for rec in self:
            if rec.category and rec.categ_id:
                domain = [
                    ('id', '!=', rec.id),
                    ('plan_id', '=', rec.plan_id.id),
                    ('category', '=', rec.category),
                    ('categ_id', '=', rec.categ_id.id),
    
                    ('segment1', '=', rec.segment1.id),
                    ('segment2', '=', rec.segment2.id),
                    ('segment3', '=', rec.segment3.id),
                    ('segment4', '=', rec.segment4.id),
                    ('segment5', '=', rec.segment5.id),
                    ('segment6', '=', rec.segment6.id),
                    ('segment7', '=', rec.segment7.id),
                    ('segment8', '=', rec.segment8.id),
                    ('segment9', '=', rec.segment9.id),
                    ('segment10', '=', rec.segment10.id),
                ]
    
                existing = self.search(domain, limit=1)
    
                if existing:
                    raise ValidationError(_(
                        "Line with the same Category, Sub-Category and Segments already exists in this plan."
                    ))
             
    @api.depends('adhoc_project_id')
    def _compute_adhoc_project_state(self):
        for rec in self:
            project = rec.adhoc_project_id
            if not project:
                rec.adhoc_project_state = False
            elif project.sub_status_id and project.sub_status_id.status_type == 'suspended':
                # Tier validation marks a rejected project's sub-status 'suspended'
                rec.adhoc_project_state = 'rejected'
            elif project.state == 'approved':
                rec.adhoc_project_state = 'approved'
            elif project.state == 'pending_approval':
                rec.adhoc_project_state = 'pending'
            else:
                rec.adhoc_project_state = 'draft'

    @api.depends('plan_id', 'plan_id.segment1')
    def _compute_project_ref_domain(self):
        """Project Code lists only approved projects of the line's organization
        (plan header org or a child of it)."""
        for rec in self:
            dom = [('state', '=', 'approved')]
            if rec.plan_id.segment1:
                dom.append(
                    ('department_id', 'child_of', rec.plan_id.segment1.id))
            rec.project_ref_domain = str(dom)

    @api.depends('plan_id')
    def _compute_adhoc_project_domain(self):
        for rec in self:
            plan = rec.plan_id._origin     
            plan_id = plan.id or 0                         
            rec.adhoc_project_domain = str([
                ('is_adhoc', '=', True),
                ('procurement_plan_id', '=', plan_id),
            ])

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
    
        company = self.env.company
        company_allowed_plans = company.allowed_analytic_plan_ids
        # The company's 5 configured project segments (Organization / Program /
        # Geo-Location / Source of Fund / Project) always show, in whatever slot
        # the config assigns them - so the plan line works on any segment layout.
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
    
                # A segment shows if it has a plan AND (that plan is allowed OR it
                # is one of the company's 5 configured project segments). Label is
                # always the analytic plan name, so columns reference the correct
                # segment on any layout.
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

    
    @api.depends('category', 'categ_id')
    def _compute_product_domain(self):
        for line in self:
            domain = []
            if line.category:
                domain.append(('type', '=', line.category))
            if line.categ_id:
                domain.append(('categ_id', 'child_of', line.categ_id.id))
            line.product_domain = str(domain) if domain else "[]"


    @api.depends('mon1', 'mon2', 'mon3', 'mon4', 'mon5', 'mon6',
             'mon7', 'mon8', 'mon9', 'mon10', 'mon11', 'mon12', 'price_unit')
    def _compute_total(self):
        for line in self:
            total_qty = sum([
                line.mon1, line.mon2, line.mon3, line.mon4, line.mon5, line.mon6,
                line.mon7, line.mon8, line.mon9, line.mon10, line.mon11, line.mon12
            ])
            line.qty = total_qty
            line.total = total_qty * line.price_unit

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            if line.product_id:
                line.uom_id = line.product_id.uom_id.id
                line.description = line.product_id.name
                line.price_unit = line.product_id.standard_price

    def _get_project_estimate(self, project):
        """Amount to bring from a project for this line's fiscal year:
        multi-year → the year-breakdown amount for the plan's fiscal year,
        in-year → the in-year financial approval, else the total estimate."""
        self.ensure_one()
        estimated = project.cost_estimate_total
        fiscal_year = self.plan_id.fiscal_year
        if project.type_of_project == 'multi_year' and fiscal_year:
            year_line = project.year_breakdown_ids.filtered(
                lambda y: y.fiscal_year_id.id == fiscal_year.id
            )
            if year_line:
                estimated = year_line[0].amount
        elif project.type_of_project == 'in_year':
            estimated = project.financial_approval_inyear
        return estimated

    def _line_project(self):
        """The project this line was pulled from: the ad hoc project, or the
        project matching the line's Segment 6 + the plan's organization."""
        self.ensure_one()
        if self.project_ref_id:
            return self.project_ref_id
        if self.adhoc_project_id:
            return self.adhoc_project_id
        if self.segment6:
            return self.env['project.project'].search([
                ('account_id', '=', self.segment6.id),
                ('department_id', '=', self.plan_id.segment1.id),
            ], limit=1)
        return self.env['project.project']

    def _refresh_from_project(self):
        """Re-pull segments/budget code/amount from the linked project and
        clear the 'updated' flag. Only meaningful while the plan is editable."""
        for line in self:
            # A line that came from a budget combination is persistent - keep its
            # combination amount/source of fund; just clear the updated flag.
            if ('budget_combination_id' in line._fields
                    and line.budget_combination_id):
                line.is_updated = False
                continue
            project = line._line_project()
            if not project:
                line.is_updated = False
                continue
            line.write({
                'segment3': project.x_plan4_id.id,
                'segment4': project.x_plan5_id.id,
                'segment5': project.x_plan6_id.id,
                'budget_code_id': project.budget_code_id.id,
                'estimated_amounts': line._get_project_estimate(project),
                'is_updated': False,
            })
    
    def action_view_po_line(self):
        self.ensure_one()

        return {
            'name': _('Purchase Order Lines'),
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order.line',
            'view_mode': 'list,form',
            'domain': [
                ('procurement_plan_line_id', '=', self.id),
            ],
            'context': {
                'search_default_groupby_order': 1,
            },
        }        

    def _project_is_multi_source(self, project):
        """A project split across several sources of fund (co-financing) has
        more than one budget combination. Guarded so it is safe when the Project
        module (which defines the combinations) is not installed."""
        return ('budget_combination_ids' in project._fields
                and len(project.budget_combination_ids) > 1)

    def _apply_project_defaults(self, project):
        """Fill the line's shared segments from the project.

        Single-source project -> also fill the Source of Fund and the full
        estimate; the line is complete. Multi-source (co-financing) project ->
        leave Source of Fund blank and the amount 0, so the user pulls each
        source in as its own line via "Select Combination" (each carries its
        own percentage-based amount). This avoids stamping the full total on a
        line that is really only one of several sources."""
        self.ensure_one()
        company = self.env.company

        def _seg(plan):
            # The segment slot the company assigns to this analytic plan.
            return plan.segments if plan else None

        def _proj_val(plan):
            # The project's analytic account for that plan (x_plan<id>_id).
            if not plan:
                return False
            fname = 'x_plan%d_id' % plan.id
            return project[fname] if fname in project._fields else False

        vals = {'budget_code_id': project.budget_code_id.id}
        # Organization
        org_seg = _seg(company.project_org_plan_id)
        if org_seg and project.department_id:
            vals[org_seg] = project.department_id.id
        # Project (analytic account) - filled once the project is approved.
        proj_seg = _seg(company.project_analytic_plan_id)
        if proj_seg and project.account_id:
            vals[proj_seg] = project.account_id.id
        # Program
        prog_seg = _seg(company.project_programme_plan_id)
        if prog_seg:
            v = _proj_val(company.project_programme_plan_id)
            vals[prog_seg] = v.id if v else False
        # Geo-Location
        geo_seg = _seg(company.project_geo_plan_id)
        if geo_seg:
            v = _proj_val(company.project_geo_plan_id)
            vals[geo_seg] = v.id if v else False
        # Source of Fund: single-source -> fill + full estimate; multi-source
        # (co-financing) -> leave blank + 0 (each source pulled via Select
        # Combination).
        src_seg = _seg(company.project_funding_plan_id)
        if self._project_is_multi_source(project):
            if src_seg:
                vals[src_seg] = False
            vals['estimated_amounts'] = 0.0
        else:
            if src_seg:
                v = _proj_val(company.project_funding_plan_id)
                vals[src_seg] = v.id if v else False
            vals['estimated_amounts'] = self._get_project_estimate(project)
        self.update(vals)

    @api.depends('procurement_plan_item_id', 'plan_id.name', 'sequence')
    def _compute_display_name(self):
        # Before approval there is no Procurement Line ID yet: show
        # "PPP/0032 - Line 1" instead of "Unnamed".
        for line in self:
            line.display_name = line.procurement_plan_item_id or (
                _("%(plan)s - Line %(seq)s", plan=line.plan_id.name or _("New"),
                  seq=line.sequence or '')
            )

    def _category_budget_code(self):
        """Default budget code of the Sub-Category (expense account for goods,
        income account otherwise - same rule as before)."""
        self.ensure_one()
        if not self.categ_id:
            return False
        if self.category == 'consu':
            return self.categ_id.property_account_expense_categ_id.id
        return self.categ_id.property_account_income_categ_id.id

    @api.onchange('categ_id')
    def _onchange_categ_budget_code(self):
        for line in self:
            if line.categ_id and not line.project_ref_id:
                code = line._category_budget_code()
                if code:
                    line.budget_code_id = code

    @api.onchange('project_ref_id')
    def _onchange_project_ref_id(self):
        """Selecting a Project Code fills the Project Segment (segment6) and the
        other segments from the project. Organization is already enforced by the
        field domain (approved + org)."""
        for line in self:
            project = line.project_ref_id
            if not project:
                continue
            # Persistent combination lines keep their combination amount/source.
            if ('budget_combination_id' in line._fields
                    and line.budget_combination_id):
                continue
            line._apply_project_defaults(project)

    @api.onchange('adhoc_project_id')
    def _onchange_adhoc_project_id(self):
        for line in self:
            project = line.adhoc_project_id
            if not project:
                continue
            # A line that already came from a budget combination is persistent -
            # never overwrite its combination amount / source of fund with the
            # full project estimate just because the project field was touched.
            if ('budget_combination_id' in line._fields
                    and line.budget_combination_id):
                continue
            # Only validation is the organization: auto-populate only when the
            # project's organization is the plan header org or a child of it.
            if line.plan_id.segment1 and project.department_id:
                in_org = project.search_count([
                    ('id', '=', project.id),
                    ('department_id', 'child_of', line.plan_id.segment1.id),
                ])
                if not in_org:
                    continue
            line._apply_project_defaults(project)

    @api.onchange('segment6')
    def _onchange_segment6_project(self):
        """When a normal project's analytic account is chosen as the Project
        (Segment 6), auto-fill the rest of the segments from that project.

        The only validation is the organization: the project is picked up and
        auto-populated only when its organization is the plan header
        organization or a child of it."""
        for line in self:
            # Project selection is handled by _onchange_project_ref_id /
            # _onchange_adhoc_project_id.
            if line.project_ref_id or line.adhoc_project_id or not line.segment6:
                continue
            # Persistent combination lines are never re-populated (would wipe the
            # combination's amount / source of fund).
            if ('budget_combination_id' in line._fields
                    and line.budget_combination_id):
                continue
            domain = [('account_id', '=', line.segment6.id)]
            if line.plan_id.segment1:
                domain.append(
                    ('department_id', 'child_of', line.plan_id.segment1.id))
            project = self.env['project.project'].search(domain, limit=1)
            if not project:
                continue
            line._apply_project_defaults(project)

    def copy(self, default=None):
        """Copy a plan line WITHOUT auto-subscribing followers/tracking, so a
        revision deep-copy never hits "a partner cannot follow twice the same
        object" on the line."""
        return super(
            ProcurementPlanLine,
            self.with_context(
                mail_create_nosubscribe=True, tracking_disable=True),
        ).copy(default)

    def copy_data(self, default=None):
        """Never carry followers/messages/activities onto a copied line."""
        vals_list = super().copy_data(default=default)
        for vals in vals_list:
            vals.pop('message_follower_ids', None)
            vals.pop('message_ids', None)
            vals.pop('activity_ids', None)
        return vals_list

    def _link_adhoc_project(self):
        """Keep the ad hoc project pointing back to this line AND to this plan,
        so it stays within the plan-line field's domain (procurement_plan_id).
        Fixes the Ad Hoc Project value disappearing on re-open."""
        for rec in self:
            if rec.adhoc_project_id:
                # procurement_plan_id is computed from the plan lines on the
                # project side now, so only the back-pointer is written here.
                rec.adhoc_project_id.sudo().write({
                    'adhoc_plan_line_id': rec.id,
                })

    @api.model_create_multi
    def create(self, vals_list):
        # A revision deep-copy (tbip_revision) force-copies lines and passes the
        # source line's followers in the create vals. Combined with mail's
        # auto-subscribe, that inserts the same follower twice ("a partner cannot
        # follow twice the same object"). Strip mail/audit state from the vals so
        # a copied line starts clean.
        for vals in vals_list:
            if not isinstance(vals, dict):
                continue
            vals.pop('message_follower_ids', None)
            vals.pop('message_ids', None)
            vals.pop('activity_ids', None)
        records = super(ProcurementPlanLine, self.with_context(
            mail_create_nosubscribe=True)).create(vals_list)
        records._link_adhoc_project()
        records._auto_fetch_available_budget()
        return records

    def write(self, vals):
        self._check_not_carried_forward(vals)
        result = super().write(vals)
        if vals.get('adhoc_project_id'):
            self._link_adhoc_project()
        if self._BUDGET_MATCH_FIELDS.intersection(vals):
            self._auto_fetch_available_budget()
        if {'estimated_amounts', 'product_detail_ids'}.intersection(vals):
            self._check_details_within_estimate()
        if 'estimated_amounts' in vals:
            self._check_estimate_not_below_committed()
        return result

    def _check_details_within_estimate(self):
        """Level 2 details must not total more than the line's Est. Amount.
        Run on edit (write) only: a revision copy creates its lines, so a plan
        whose figures are out of step can still be revised and corrected."""
        for line in self:
            total = sum(line.product_detail_ids.mapped('estimated_amounts'))
            if line.product_detail_ids and total > line.estimated_amounts:
                raise ValidationError(_(
                    "%(line)s: Level 2 details total %(total)s, more than the "
                    "line's Est. Amount %(est)s. Lower the details or raise the "
                    "Est. Amount."
                ) % {
                    'line': line.procurement_plan_item_id or line.description
                    or _('Line %s') % line.sequence,
                    'total': '{:,.2f}'.format(total),
                    'est': '{:,.2f}'.format(line.estimated_amounts),
                })

    # Fields the approved-budget match depends on (see _fetch_available_budget).
    _BUDGET_MATCH_FIELDS = frozenset(
        ['budget_code_id', 'product_detail_ids']
        + [f'segment{i}' for i in range(1, 11)])

    def _auto_fetch_available_budget(self):
        """Once the fiscal year's budget is approved, keep Approved Budget in
        step with the line's combination without the user clicking Fetch Budget."""
        lines = self.filtered(lambda l: l.plan_id.fy_budget_approved)
        if lines:
            lines._fetch_available_budget()


    def action_view_line(self):
        self.ensure_one()
        return {
            "name": "Plan Line",
            "type": "ir.actions.act_window",
            "res_model": "procurement.plan.line",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
            "context": {"show_tab": "plan"},
        }
        
        
    def action_view_product_approved_lines(self):
        self.ensure_one()
        return {
            "name": "Plan Line",
            "type": "ir.actions.act_window",
            "res_model": "procurement.plan.line",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
             "context": {"show_tab": "approved"},
        }
        
        
        
    def _release_line_budget(self):
        """Reset requested budget for the segment lines of these plan lines."""
        for seg in self.mapped('product_detail_ids.segment_detail_ids'):
            account = seg._get_product_account()
            if not account:
                continue
            budget = seg._find_budget_line(account)
            if budget:
                budget.requested_amount = 0.0

    def unlink(self):
        # SCM.P01.3.9 - a line removed from an already-approved plan is archived
        # (soft-delete, kept for audit) rather than hard-deleted. So is a line
        # carried over into a revision (SCM.P01.2.2): removing it from the
        # draft revision archives it. Lines on plans that were never approved,
        # and lines added in the revision, are deleted as before.
        to_archive = self.filtered(
            lambda l: l.origin_line_id or (
                l.plan_id and l.plan_id.state in ('hod_approved', 'approved')))
        to_delete = self - to_archive

        # Release budget for every line being removed (archived or deleted).
        self._release_line_budget()

        if to_archive:
            to_archive.write({'active': False})
        if to_delete:
            return super(ProcurementPlanLine, to_delete).unlink()
        return True
    
    def _generate_procurement_plan_item_id(self):
        # SCM.P01.2.8 / P01.3.10 - an ID, once given, is never regenerated, so
        # a revision keeps each line's original ID. Only a line without one (new)
        # is numbered, under the plan's original reference (PPP/0044, not
        # PPP/0044-01) with the next number not already used in the plan.
        for rec in self:
            if rec.procurement_plan_item_id or not rec.plan_id or not rec.sequence:
                continue
            if rec.origin_line_id.procurement_plan_item_id:
                rec.procurement_plan_item_id = rec.origin_line_id.procurement_plan_item_id
                continue
            base = rec.plan_id._revision_base_name()
            taken = set(rec.plan_id.with_context(active_test=False)
                        .line_ids.mapped('procurement_plan_item_id'))
            number = rec.sequence
            while f"{base} - {number}" in taken:
                number += 1
            rec.procurement_plan_item_id = f"{base} - {number}"

    @api.constrains('procurement_plan_item_id', 'plan_id')
    def _check_unique_item_id(self):
        # SCM.P01.3.10 - a Line ID must be unique within its procurement plan.
        for rec in self:
            if not rec.procurement_plan_item_id or not rec.plan_id:
                continue
            duplicate = self.search_count([
                ('id', '!=', rec.id),
                ('plan_id', '=', rec.plan_id.id),
                ('procurement_plan_item_id', '=', rec.procurement_plan_item_id),
            ])
            if duplicate:
                raise ValidationError(_(
                    "Duplicate Line ID '%s' in this procurement plan. "
                    "Each line must have a unique ID."
                ) % rec.procurement_plan_item_id)
    

class ProcurementPlanProductDetail(models.Model):
    _name = "procurement.plan.product.detail"
    _description = "Procurement Plan Product Detail"
    

    line_id = fields.Many2one("procurement.plan.line", ondelete="cascade")
    sequence = fields.Integer(string="Sequence", default=1)
    product_id = fields.Many2one(
        "product.product",
        string="Expense"
    )

    procurement_method = fields.Many2one(
        "procurement.methods",
        string="Procurement Method"
    )

    objective = fields.Char()
    estimated_amount = fields.Float()
    segment_detail_ids = fields.One2many(
        "procurement.plan.segment.detail",
        "product_detail_id",
        string="Segment Details"
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id.id,
        required=True
    )

    estimated_amounts = fields.Monetary(
        string="Estimated Amounts",
        currency_field="currency_id",
        compute="_compute_est_total",
        store=True
    )
    readonly_fields = fields.Boolean(
        related="line_id.readonly_fields",
        store=False
    )

    # L2 segments + budget code default from the plan line (L1) but stay
    # editable per detail row: computed + stored + readonly=False.
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1", compute="_compute_from_line", store=True, readonly=False)
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2", compute="_compute_from_line", store=True, readonly=False)
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3", compute="_compute_from_line", store=True, readonly=False)
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4", compute="_compute_from_line", store=True, readonly=False)
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5", compute="_compute_from_line", store=True, readonly=False)
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6", compute="_compute_from_line", store=True, readonly=False)
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7", compute="_compute_from_line", store=True, readonly=False)
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8", compute="_compute_from_line", store=True, readonly=False)
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9", compute="_compute_from_line", store=True, readonly=False)
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10", compute="_compute_from_line", store=True, readonly=False)
    budget_approved = fields.Boolean(related="line_id.plan_id.budget_approved",store=False)
    parent_budget_code_id = fields.Many2one('account.account', string="Parent Budget Code", related="line_id.budget_code_id")
    budget_code_id = fields.Many2one('account.account', string="Budget Code", compute="_compute_from_line", store=True, readonly=False,
                                     domain="[('system_defined', '=', False), "
                                    "('account_type', 'in', ['expense', 'asset_fixed', 'asset_current', 'asset_non_current'])]")

    @api.depends(
        "line_id.segment1", "line_id.segment2", "line_id.segment3",
        "line_id.segment4", "line_id.segment5", "line_id.segment6",
        "line_id.segment7", "line_id.segment8", "line_id.segment9",
        "line_id.segment10", "line_id.budget_code_id",
    )
    def _compute_from_line(self):
        allowed_types = ('expense', 'asset_fixed', 'asset_current', 'asset_non_current')
        for rec in self:
            line = rec.line_id
            for i in range(1, 11):
                rec[f"segment{i}"] = line[f"segment{i}"].id if line else False
            code = line.budget_code_id if line else False
            if code and not code.system_defined and code.account_type in allowed_types:
                rec.budget_code_id = code.id
            else:
                rec.budget_code_id = False
    is_readonly=fields.Boolean(related="line_id.is_readonly")
    date_from = fields.Date(string="Procurement Start Date")
    date_to = fields.Date(string="Procurement End Date")
    lots = fields.Integer(string="Lots", default=1)
    est_unit_price = fields.Monetary(string="Est Unit Price", currency_field="currency_id")
    procurement_category = fields.Selection(
       related="line_id.category",
        string="Procurement Category"
    )

    @api.depends("lots", "est_unit_price")
    def _compute_est_total(self):
        for rec in self:
            rec.estimated_amounts = rec.lots * rec.est_unit_price

    @api.constrains('date_from', 'date_to')
    def _check_procurement_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError(_(
                    "Procurement Start Date (%(start)s) must be on or before "
                    "Procurement End Date (%(end)s)."
                ) % {'start': rec.date_from, 'end': rec.date_to})
            # Procurement must take place within the plan's fiscal year.
            fy = rec.line_id.plan_id.fiscal_year
            if not fy or not fy.date_from or not fy.date_to:
                continue
            for date, label in [
                (rec.date_from, _("Procurement Start Date")),
                (rec.date_to, _("Procurement End Date")),
            ]:
                if date and not (fy.date_from <= date <= fy.date_to):
                    raise ValidationError(_(
                        "%(label)s (%(date)s) must fall within fiscal year "
                        "%(fy)s (%(fy_from)s to %(fy_to)s)."
                    ) % {
                        'label': label, 'date': date, 'fy': fy.name,
                        'fy_from': fy.date_from, 'fy_to': fy.date_to,
                    })

    def write(self, vals):
        result = super().write(vals)
        if {'lots', 'est_unit_price'}.intersection(vals):
            self.mapped('line_id')._check_details_within_estimate()
        return result

    def add_details(self):
        self.ensure_one()
        return {
            "name": "Product Detail",
            "type": "ir.actions.act_window",
            "res_model": "procurement.plan.product.detail",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }
    
    # @api.depends("segment_detail_ids.est_total_amount")
    # def _compute_estimated_amount(self):
    #     for rec in self:
    #         rec.estimated_amounts = sum(
    #             rec.segment_detail_ids.mapped("est_total_amount")
    #         )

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
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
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
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    
    
    def unlink(self):
        parent_lines = self.mapped('line_id')
    
        result = super().unlink()
    
        for parent in parent_lines:
            total = sum(parent.product_detail_ids.mapped('estimated_amounts'))
            segment_lines = parent.product_detail_ids.mapped('segment_detail_ids')
    
            for seg in segment_lines:
                account = seg._get_product_account()
                if not account:
                    continue
    
                budget = seg._find_budget_line(account)
                if not budget:
                    continue
    
                budget.requested_amount = total  
        return result

class ProcurementPlanSegmentDetail(models.Model):
    _name = "procurement.plan.segment.detail"
    _description = "Segment Detail"

    sequence = fields.Integer(string="Sequence", default=1)
    product_detail_id = fields.Many2one(
        "procurement.plan.product.detail",
        ondelete="cascade"
    )
    # L2 segments + budget code default from the plan line (L1) but stay
    # editable: computed + stored + readonly=False = auto-populated on open,
    # still overridable per detail row.
    segment1 = fields.Many2one("account.analytic.account", string="Segment 1", compute="_compute_from_line", store=True, readonly=False)
    segment2 = fields.Many2one("account.analytic.account", string="Segment 2", compute="_compute_from_line", store=True, readonly=False)
    segment3 = fields.Many2one("account.analytic.account", string="Segment 3", compute="_compute_from_line", store=True, readonly=False)
    segment4 = fields.Many2one("account.analytic.account", string="Segment 4", compute="_compute_from_line", store=True, readonly=False)
    segment5 = fields.Many2one("account.analytic.account", string="Segment 5", compute="_compute_from_line", store=True, readonly=False)
    segment6 = fields.Many2one("account.analytic.account", string="Segment 6", compute="_compute_from_line", store=True, readonly=False)
    segment7 = fields.Many2one("account.analytic.account", string="Segment 7", compute="_compute_from_line", store=True, readonly=False)
    segment8 = fields.Many2one("account.analytic.account", string="Segment 8", compute="_compute_from_line", store=True, readonly=False)
    segment9 = fields.Many2one("account.analytic.account", string="Segment 9", compute="_compute_from_line", store=True, readonly=False)
    segment10 = fields.Many2one("account.analytic.account", string="Segment 10", compute="_compute_from_line", store=True, readonly=False)
    procurement_category = fields.Selection(
       related="product_detail_id.line_id.category",
        string="Procurement Category"
    )

    date_from = fields.Date()
    date_to = fields.Date()

    budget_code_id = fields.Many2one('account.account', string="Budget Code", compute="_compute_from_line", store=True, readonly=False)

    @api.depends(
        "product_detail_id.line_id.segment1", "product_detail_id.line_id.segment2",
        "product_detail_id.line_id.segment3", "product_detail_id.line_id.segment4",
        "product_detail_id.line_id.segment5", "product_detail_id.line_id.segment6",
        "product_detail_id.line_id.segment7", "product_detail_id.line_id.segment8",
        "product_detail_id.line_id.segment9", "product_detail_id.line_id.segment10",
        "product_detail_id.line_id.budget_code_id",
    )
    def _compute_from_line(self):
        for rec in self:
            line = rec.product_detail_id.line_id
            for i in range(1, 11):
                rec[f"segment{i}"] = line[f"segment{i}"].id if line else False
            rec.budget_code_id = line.budget_code_id.id if line else False
    
    approved_budget_amount = fields.Monetary(string="Approved Budget Amount", currency_field="currency_id")
    lots = fields.Integer(string="Lots", default=1)
    est_unit_price = fields.Monetary(string="Est Unit Price", currency_field="currency_id")
    currency_id = fields.Many2one("res.currency", string="Currency", default=lambda self: self.env.company.currency_id.id)
    est_total_amount = fields.Monetary(string="Est Total Amount", compute="_compute_est_total", currency_field="currency_id", store=True)
    readonly_fields = fields.Boolean(
        related="product_detail_id.readonly_fields",
        store=False
    )
    budget_approved = fields.Boolean(related="product_detail_id.line_id.plan_id.budget_approved",store=False)
    is_readonly=fields.Boolean(related="product_detail_id.is_readonly")

    @api.depends("lots", "est_unit_price")
    def _compute_est_total(self):
        for rec in self:
            rec.est_total_amount = rec.lots * rec.est_unit_price

    @api.constrains('lots', 'est_unit_price')
    def _check_estimated_amount(self):
        for rec in self:
            plan_line = rec.product_detail_id.line_id
            if not plan_line:
                continue

            total_amount = sum(
                plan_line.product_detail_ids
                .mapped('segment_detail_ids')
                .mapped('est_total_amount')
            )

            if total_amount > plan_line.estimated_amounts:
                raise ValidationError(_(
                    "Total estimated amount exceeds the Procurement Plan estimate.\n\n"
                    "Allowed Amount : %.2f\n"
                    "Current Total : %.2f"
                ) % (
                    plan_line.estimated_amounts,
                    total_amount
                ))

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
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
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
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    

    def _get_product_account(self):
        self.ensure_one()

        line = self.product_detail_id.line_id
        print("------------------------------line",line)
        product = self.product_detail_id.product_id
        print("------------------------------product",product)
        categ = product.categ_id
        print("------------------------------categ",categ)

        if line.category == 'consu':
            account = (
                product.property_account_expense_id
                or categ.property_account_expense_categ_id
            )
            print("------------------------------account",account)
        else:
            account = (
                product.property_account_income_id
                or categ.property_account_income_categ_id
            )

        return account
    
    def _find_budget_line(self, account):
        print("------------------------------account",account)
        self.ensure_one()

        domain = [
            ('account_id', '=', account.id),
            ('date_from', '<=', self.date_from),
            ('date_to', '>=', self.date_to),
        ]

        for i in range(1, 11):
            seg = getattr(self, f'segment{i}')
            domain.append((f'segment{i}', '=', seg.id if seg else False))
        print("------------------------------domain",domain)
        budget = self.env['budget.distribution'].search(domain, limit=1)
        print("------------------------------budget",budget)
        return budget


    @api.onchange(
        'product_detail_id',
        'date_from', 'date_to',
        'segment1','segment2','segment3','segment4','segment5',
        'segment6','segment7','segment8','segment9','segment10','product_detail_id'
    )
    def _onchange_budget(self):
        for rec in self:
            if not rec.product_detail_id or not rec.date_from or not rec.date_to:
                continue

            account = rec._get_product_account()
            print("------------------------------account",account)
            if not account:
                continue

            budget = rec._find_budget_line(account)
            print("------------------------------budget",budget)
            if budget:
                rec.budget_code_id = account.id
                rec.approved_budget_amount = budget.approved_amount
            else:
                rec.budget_code_id = account.id
                
                
                
    

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            account = rec._get_product_account()
            if account:
                budget = rec._find_budget_line(account)
                if budget:
                    rec.budget_code_id = account.id
                    rec.approved_budget_amount = budget.approved_amount
                    rec._onchange_update_budget_requested()
                    
        return records
    
    def write(self, vals):
        result = super().write(vals)
    
        trigger_fields = {
            'lots', 'est_unit_price',
            'date_from', 'date_to',
            'segment1','segment2','segment3','segment4','segment5',
            'segment6','segment7','segment8','segment9','segment10','product_detail_id'
        }
    
        if trigger_fields.intersection(vals.keys()):
            for rec in self:
                rec._onchange_update_budget_requested()
    
        return result
    
    
    @api.onchange(
    'lots', 'est_unit_price',
    'date_from', 'date_to',
    'segment1','segment2','segment3','segment4','segment5',
    'segment6','segment7','segment8','segment9','segment10','product_detail_id'
    )
    def _onchange_update_budget_requested(self):
        for rec in self:
            if not rec.date_from or not rec.date_to:
                return
    
            account = rec._get_product_account()
            if not account:
                return
    
            budget = rec._find_budget_line(account)   
                     
            if not budget:
                return
    
            
            matching_lines = self.search([
                ('date_from', '=', rec.date_from),
                ('date_to', '=', rec.date_to),
                *[(f'segment{i}', '=', getattr(rec, f'segment{i}').id if getattr(rec, f'segment{i}') else False)
                  for i in range(1, 11)]
            ])
            
                
            parent_line = rec.product_detail_id.line_id
            total = sum(parent_line.product_detail_ids.mapped('estimated_amounts'))   
            budget.requested_amount = total
            
            
    def unlink(self):
        affected_records = []  
        for rec in self:
            if not rec.date_from or not rec.date_to:
                continue
    
            account = rec._get_product_account()
            if not account:
                continue
    
            budget = rec._find_budget_line(account)
            if not budget:
                continue
    
            affected_records.append((budget, rec.product_detail_id.line_id))
    
        result = super().unlink()
    
    
        for budget, parent_line in affected_records:
            total = sum(parent_line.product_detail_ids.mapped('estimated_amounts'))
            budget.requested_amount = total
    
        return result
    
    
    @api.constrains(
    'product_detail_id',
    'date_from', 'date_to',
    'segment1','segment2','segment3','segment4','segment5',
    'segment6','segment7','segment8','segment9','segment10'
    )
    def _check_unique_segment_dates(self):
        for rec in self:
            if not rec.date_from or not rec.date_to:
                continue
    
            domain = [
                ('id', '!=', rec.id),
                ('product_detail_id', '=', rec.product_detail_id.id),
                ('date_from', '<=', rec.date_to),
                ('date_to', '>=', rec.date_from),
            ]
    
            for i in range(1, 11):
                seg = getattr(rec, f'segment{i}')
                domain.append(
                    (f'segment{i}', '=', seg.id if seg else False)
                )
    
            duplicate = self.search(domain, limit=1)
    
            if duplicate:
                raise ValidationError(_(
                    "Line already exists with the same Segments and Date Range."
                ))
