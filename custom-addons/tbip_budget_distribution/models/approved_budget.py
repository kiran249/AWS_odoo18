import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError,UserError

import logging
_logger = logging.getLogger(__name__)



# Ceiling type classifications (budget.ceiling.type.type) grouped by the side
# of the budget they belong to. Extra Budgetary Funds is treated as revenue.
REVENUE_CEILING_TYPES = (
    'tax',
    'non_tax',
    'technical_revenue',
    'centrally_managed',
    'extra_budgetary_funds',
)
EXPENDITURE_CEILING_TYPES = (
    'recurrent_expenditure',
    'capital_expenditure',
    'technical_expenditure',
    'centrally_managed_expenses',
)


class AdvanceBudget(models.Model):
    _name = 'approved.budget'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin']
    _description = 'Approved Budget'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    
    active = fields.Boolean(default=True)


    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
    )
    
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    
    approved_budget_revenue_line_ids = fields.One2many(
        'approved.budget.line',
        'approved_budget_id',
        domain=[('budget_type', '=', 'revenue')],
        string='Approved Budget Revenue Lines',
    )

    approved_budget_expenditure_line_ids = fields.One2many(
        'approved.budget.line',
        'approved_budget_id',
        domain=[('budget_type', '=', 'expenditure')],
        string='Approved Budget Expenditure Lines',
    )

    approved_budget_summary_line_ids = fields.One2many(
        'approved.budget.line',
        'approved_budget_id',
        domain=[('budget_type', '=', 'summary')],
        string='Summary Lines',
    )
    state = fields.Selection([('draft', 'Draft'),
                               ('pending_approval', 'Pending Approval'),
                               ('approved', 'Approved')
                               ], default='draft', tracking=True)



    @api.constrains('fiscal_year_id', 'company_id')
    def _check_unique_fiscal_year(self):
        for rec in self:
            if not rec.fiscal_year_id:
                continue
            duplicate = self.sudo().search([
                ('id', '!=', rec.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    "An Approved Budget (%(ref)s) already exists for fiscal year "
                    "%(fy)s. Only one Approved Budget is allowed per fiscal year.",
                    ref=duplicate.name,
                    fy=rec.fiscal_year_id.display_name,
                ))

    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id_duplicate(self):
        if not self.fiscal_year_id:
            return
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', (self.company_id or self.env.company).id),
        ]
        if self._origin.id:
            domain.append(('id', '!=', self._origin.id))
        duplicate = self.sudo().search(domain, limit=1)
        if duplicate:
            raise ValidationError(_(
                    "An Approved Budget (%(ref)s) already exists for fiscal year "
                    "%(fy)s. Only one Approved Budget is allowed per fiscal year.",
                    ref=duplicate.name,
                    fy=self.fiscal_year_id.display_name,
                ))
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code('approved.budget')
                vals['name'] = seq or _('New')
        return super().create(vals_list)


    def action_fetch_data(self):
        pass

    def action_fetch_revenue_data(self):
        self.ensure_one()

        self.approved_budget_revenue_line_ids.unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ])

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        revenue_vals = []

        for statement in statements:
            for line in statement.revenue_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                # analytic_domain = [
                #         ('move_line_id', '!=', False),
                #         ('before_budget_approval', '=', True),
                #         ('general_account_id', '=', line.account_id.id),
                #         ('date', '>=', self.fiscal_year_id.date_from),
                #         ('date', '<=', self.fiscal_year_id.date_to),
                #     ]

                # for field_name in segment_fields:
                #     segment = line[field_name]
                #     if segment:
                #         analytic_domain.append(
                #             (f'move_line_id.move_id.{field_name}', '=', segment.id)
                #         )

                # analytic_items = self.env['account.analytic.line'].search(analytic_domain)
                # payment_amount = sum(analytic_items.mapped('amount'))

                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'revenue',
                    'planned_amount': line.fy_approved or 0.0,
                    'approved_amount': line.fy_approved or 0.0,
                    # 'advance_amt': abs(payment_amount),
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                revenue_vals.append(vals)

            if revenue_vals:
                self.env['approved.budget.line'].create(revenue_vals)


    def action_fetch_expenditure_data(self):
        self.ensure_one()

        self.approved_budget_expenditure_line_ids.unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ])

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        expenditure_vals = []

        for statement in statements:

            for line in statement.recurrent_expenditure_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                analytic_domain = [
                        ('move_line_id', '!=', False),
                        ('before_budget_approval', '=', True),
                        ('general_account_id', '=', line.account_id.id),
                        ('date', '>=', self.fiscal_year_id.date_from),
                        ('date', '<=', self.fiscal_year_id.date_to),
                    ]

                for field_name in segment_fields:
                    segment = line[field_name]
                    if segment:
                        analytic_domain.append(
                            (f'move_line_id.move_id.{field_name}', '=', segment.id)
                        )

                analytic_items = self.env['account.analytic.line'].search(analytic_domain)
                print("----------------------analytic_items-----------------------",analytic_items)
                payment_amount = sum(analytic_items.mapped('amount'))

                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'expenditure',
                    'planned_amount': line.fy_approved or 0.0,
                    'approved_amount': line.fy_approved or 0.0,
                    'advance_amt': abs(payment_amount),
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                expenditure_vals.append(vals)

            for line in statement.capital_expenditure_line_ids:

                if not line.segment1 or not line.account_id:
                    continue

                analytic_domain = [
                        ('move_line_id', '!=', False),
                        ('before_budget_approval', '=', True),
                        ('general_account_id', '=', line.account_id.id),
                        ('date', '>=', self.fiscal_year_id.date_from),
                        ('date', '<=', self.fiscal_year_id.date_to),
                    ]

                for field_name in segment_fields:
                    segment = line[field_name]
                    if segment:
                        analytic_domain.append(
                            (f'move_line_id.move_id.{field_name}', '=', segment.id)
                        )

                analytic_items = self.env['account.analytic.line'].search(analytic_domain)
                payment_amount = sum(analytic_items.mapped('amount'))


                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'expenditure',
                    'planned_amount': line.fy_approved or 0.0,
                    'approved_amount': line.fy_approved or 0.0,
                    'advance_amt': abs(payment_amount),
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                expenditure_vals.append(vals)

            for line in statement.extra_budgetary_fund_line_ids:

                if not line.segment1 or not line.account_id:
                    continue
                analytic_domain = [
                        ('move_line_id', '!=', False),
                        ('before_budget_approval', '=', True),
                        ('general_account_id', '=', line.account_id.id),
                        ('date', '>=', self.fiscal_year_id.date_from),
                        ('date', '<=', self.fiscal_year_id.date_to),
                    ]

                for field_name in segment_fields:
                    segment = line[field_name]
                    if segment:
                        analytic_domain.append(
                            (f'move_line_id.move_id.{field_name}', '=', segment.id)
                        )

                analytic_items = self.env['account.analytic.line'].search(analytic_domain)
                payment_amount = sum(analytic_items.mapped('amount'))


                vals = {
                    'approved_budget_id': self.id,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                    'account_id': line.account_id.id,
                    'budget_type': 'expenditure',
                    'planned_amount': line.fy_approved or 0.0,
                    'approved_amount': line.fy_approved or 0.0,
                    'advance_amt': abs(payment_amount),
                }

                for field_name in segment_fields:
                    seg = line[field_name]
                    vals[field_name] = seg.id if seg else False

                expenditure_vals.append(vals)

        if expenditure_vals:
            self.env['approved.budget.line'].create(expenditure_vals)

    def action_distribute_revenue_approved_amount(self):
        self.ensure_one()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        for line in self.approved_budget_revenue_line_ids:

            tier1 = self._get_tier1_segment(line.segment1)

            if not tier1:
                continue

            source_of_fund = False

            for field_name in segment_fields:
                seg = line[field_name]

                if (
                    seg
                    and seg.plan_id
                    and seg.plan_id.source_of_fund
                ):
                    source_of_fund = seg
                    break

            summary_line = self.approved_budget_summary_line_ids.filtered(
                lambda s:
                    s.segment1.id == tier1.id
                    and s.budget_ceiling_type_id.id == line.budget_ceiling_type_id.id
                    and (
                        source_of_fund
                        and any(
                            getattr(s, f).id == source_of_fund.id
                            for f in segment_fields
                        )
                    )
            )[:1]

            if not summary_line:
                continue

            if not summary_line.planned_amount:
                continue

            ratio = (
                (line.planned_amount or 0.0)
                / summary_line.planned_amount
            )
            line.budget_percentage = ratio * 100

            line.approved_amount = (
                ratio * (summary_line.approved_amount or 0.0)
            )

    def action_distribute_expenditure_approved_amount(self):
        self.ensure_one()

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        for line in self.approved_budget_expenditure_line_ids:

            tier1 = self._get_tier1_segment(line.segment1)

            if not tier1:
                continue

            source_of_fund = False

            for field_name in segment_fields:
                seg = line[field_name]

                if (
                    seg
                    and seg.plan_id
                    and seg.plan_id.source_of_fund
                ):
                    source_of_fund = seg
                    break

            summary_line = self.approved_budget_summary_line_ids.filtered(
                lambda s:
                    s.segment1.id == tier1.id
                    and s.budget_ceiling_type_id.id == line.budget_ceiling_type_id.id
                    and (
                        source_of_fund
                        and any(
                            getattr(s, f).id == source_of_fund.id
                            for f in segment_fields
                        )
                    )
            )[:1]

            if not summary_line:
                continue

            if not summary_line.planned_amount:
                continue

            ratio = (
                (line.planned_amount or 0.0)
                / summary_line.planned_amount
            )

            line.budget_percentage = ratio * 100

            line.approved_amount = (
                ratio * (summary_line.approved_amount or 0.0)
            )


    def _get_tier1_segment(self, segment):
        """Return Tier 1 parent for a segment."""
        while segment:
            if (
                segment.tier_type_id
                and segment.tier_type_id.tier == '1'
            ):
                return segment

            segment = segment.parent_id

        return False


    # def action_fetch_summary_data(self):
    #     self.ensure_one()

    #     (
    #         self.approved_budget_revenue_line_ids
    #         | self.approved_budget_expenditure_line_ids
    #         | self.approved_budget_summary_line_ids
    #     ).unlink()

    #     statements = self.env['budget.statement'].search([
    #         ('record_type', '=', 'consolidated'),
    #         ('fiscal_year_id', '=', self.fiscal_year_id.id),
    #         ('menu_category', '=', 'state_budget_statement'),
    #     ])

    #     if not statements:
    #         raise ValidationError(
    #             _("No consolidated budget statements found.")
    #         )

    #     segment_fields = [f'segment{i}' for i in range(1, 11)]
    #     groups = {}

    #     for statement in statements:

    #         line_sets = [
    #             statement.revenue_line_ids,
    #             statement.recurrent_expenditure_line_ids,
    #             statement.capital_expenditure_line_ids,
    #             statement.extra_budgetary_fund_line_ids,
    #         ]

    #         for lines in line_sets:
    #             for line in lines:

    #                 if not line.segment1:
    #                     continue

    #                 tier1 = self._get_tier1_segment(line.segment1)

    #                 if not tier1:
    #                     continue

    #                 source_of_fund = False
    #                 source_of_fund_field = False

    #                 for field_name in segment_fields:
    #                     seg = line[field_name]

    #                     if (
    #                         seg
    #                         and seg.plan_id
    #                         and seg.plan_id.source_of_fund
    #                     ):
    #                         source_of_fund = seg
    #                         source_of_fund_field = field_name
    #                         break

    #                 key = (
    #                     tier1.id,
    #                     line.budget_ceiling_type_id.id,
    #                     source_of_fund.id if source_of_fund else False,
    #                 )

    #                 if key not in groups:
    #                     groups[key] = {
    #                         'planned_amount': 0.0,
    #                         'source_of_fund_field': source_of_fund_field,
    #                     }

    #                 groups[key]['planned_amount'] += (
    #                     line.fy_approved or 0.0
    #                 )

    #     summary_vals = []

    #     for (
    #         tier1_id,
    #         ceiling_type_id,
    #         source_of_fund_id,
    #     ), values in groups.items():

    #         vals = {
    #             'approved_budget_id': self.id,
    #             'budget_type': 'summary',
    #             'segment1': tier1_id,
    #             'budget_ceiling_type_id': ceiling_type_id,
    #             'planned_amount': values['planned_amount'],
    #             'approved_amount': values['planned_amount'],
    #         }

    #         source_field = values['source_of_fund_field']

    #         if source_field and source_of_fund_id:
    #             vals[source_field] = source_of_fund_id

    #         summary_vals.append(vals)

    #     summary_lines = self.env['approved.budget.line']
    #     if summary_vals:
    #         summary_lines = self.env['approved.budget.line'].create(
    #             summary_vals
    #         )

    #     self._split_summary_into_revenue_expenditure(summary_lines)

    def _ancestor_at_coa_level(self, account, target_level=2):
        """Walk up to the ancestor whose coa_level == target_level.
        Reads with show_parent_account + sudo so 'view' parents don't raise."""
        node = account.sudo().with_context(show_parent_account=True)
        while node:
            if node.coa_level == target_level:
                return node
            if node.coa_level and node.coa_level < target_level:
                return False
            node = node.parent_id          # already sudo/context-carried
        return False

    def _subgroup_of(self, account):
        """Sub Group (account.chapter) of an account, else False.
        Reads account.account with show_parent_account + sudo so view-type
        accounts never raise AccessError."""
        if not account:
            return False
        account = account.sudo().with_context(show_parent_account=True)
        return account.account_chapter_id

    def action_fetch_summary_data(self):
        self.ensure_one()
        self = self.with_context(show_parent_account=True)

        (
            self.approved_budget_revenue_line_ids
            | self.approved_budget_expenditure_line_ids
            | self.approved_budget_summary_line_ids
        ).unlink()

        statements = self.env['budget.statement'].search([
            ('record_type', '=', 'consolidated'),
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('menu_category', '=', 'state_budget_statement'),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ])
        if not statements:
            raise ValidationError(_("State Budget Statement for Fiscal Year %s is not approved.") % self.fiscal_year_id.name)

        segment_fields = [f'segment{i}' for i in range(1, 11)]
        groups = {}

        for statement in statements:
            line_sets = [
                statement.revenue_line_ids,
                statement.recurrent_expenditure_line_ids,
                statement.capital_expenditure_line_ids,
                statement.extra_budgetary_fund_line_ids,
            ]
            for lines in line_sets:
                for line in lines:
                    if not line.segment1:
                        continue

                    tier1 = self._get_tier1_segment(line.segment1)
                    if not tier1:
                        continue

                    source_of_fund = False
                    source_of_fund_field = False
                    for field_name in segment_fields:
                        seg = line[field_name]
                        if seg and seg.plan_id and seg.plan_id.source_of_fund:
                            source_of_fund = seg
                            source_of_fund_field = field_name
                            break

                    # sub group (account.chapter) is the grouping dimension
                    sub_group = self._subgroup_of(line.account_id)

                    key = (
                        tier1.id,
                        line.budget_ceiling_type_id.id,
                        source_of_fund.id if source_of_fund else False,
                        sub_group.id if sub_group else False,
                    )

                    if key not in groups:
                        groups[key] = {
                            'planned_amount': 0.0,
                            'source_of_fund_field': source_of_fund_field,
                        }
                    groups[key]['planned_amount'] += (line.fy_approved or 0.0)

        summary_vals = []
        for (
            tier1_id,
            ceiling_type_id,
            source_of_fund_id,
            sub_group_id,
        ), values in groups.items():

            vals = {
                'approved_budget_id': self.id,
                'budget_type': 'summary',
                'segment1': tier1_id,
                'budget_ceiling_type_id': ceiling_type_id,
                'sub_group_id': sub_group_id,
                'planned_amount': values['planned_amount'],
                'approved_amount': values['planned_amount'],
            }

            source_field = values['source_of_fund_field']
            if source_field and source_of_fund_id:
                vals[source_field] = source_of_fund_id

            summary_vals.append(vals)

        summary_lines = self.env['approved.budget.line']
        if summary_vals:
            summary_lines = self.env['approved.budget.line'].create(summary_vals)

        self._split_summary_into_revenue_expenditure(summary_lines)


    def _split_summary_into_revenue_expenditure(self, summary_lines):
        """Split each summary line into a revenue or expenditure line based on
        the ceiling type classification (``budget.ceiling.type.type``), keeping
        a link back to the originating summary line via ``summary_line_id``.

        Extra Budgetary Funds is classified as revenue. Summary lines whose
        ceiling type has no/unrecognised classification are left in the summary
        only and are not split."""
        self.ensure_one()
        segment_fields = [f'segment{i}' for i in range(1, 11)]
        split_vals = []

        for summary in summary_lines:
            ceiling_type = summary.budget_ceiling_type_id.type

            if ceiling_type in REVENUE_CEILING_TYPES:
                budget_type = 'revenue'
            elif ceiling_type in EXPENDITURE_CEILING_TYPES:
                budget_type = 'expenditure'
            else:
                continue

            vals = {
                'approved_budget_id': self.id,
                'budget_type': budget_type,
                'summary_line_id': summary.id,
                'budget_ceiling_type_id': summary.budget_ceiling_type_id.id,
                'account_id': summary.account_id.id,
                'sub_group_id': summary.sub_group_id.id,
                'planned_amount': summary.planned_amount,
                'approved_amount': summary.approved_amount,
            }

            for field_name in segment_fields:
                seg = summary[field_name]
                vals[field_name] = seg.id if seg else False

            split_vals.append(vals)

        if split_vals:
            self.env['approved.budget.line'].create(split_vals)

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
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for node in arch.xpath("//field"):
            field_name = node.get('name')
            if not field_name or not field_name.startswith('segment'):
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1,
            )
            if not plan or plan not in company_allowed_plans:
                node.set('column_invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
            node.set('string', plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(
                user, allowed_field, self.env['account.analytic.account'],
            )
            allowed_ids = allowed_values.ids
            if allowed_ids:
                node.set(
                    'domain',
                    f"[('id','child_of',{allowed_ids}),"
                    f"('block_entries','=',False)]",
                )
            else:
                node.set(
                    'domain',
                    f"[('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]",
                )
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    # ── Paste these methods into the AdvanceBudget class (approved.budget) ──────────

    def action_export_summary_template(self):
        self.ensure_one()

        import io, base64
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, Protection
        from openpyxl.utils import get_column_letter

        summary_lines = self.approved_budget_summary_line_ids

        wb = Workbook()
        ws = wb.active
        ws.title = 'Approved Budget Summary'

        header_font = Font(bold=True, color='FFFFFF', size=11)
        header_fill = PatternFill(start_color='4472C4', fill_type='solid')
        locked_font = Font(color='1F3864')
        locked_fill = PatternFill(start_color='E2EFDA', fill_type='solid')
        edit_fill   = PatternFill(start_color='FFFDE7', fill_type='solid')
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin'),
        )
        center = Alignment(horizontal='center')
        left   = Alignment(horizontal='left')
        right  = Alignment(horizontal='right')

        fy = self.fiscal_year_id
        fy_label = fy.name if fy else 'FY'

        empty_mode = not summary_lines

        # ── Headers ──
        headers = [
            'Org Code', 'Organization',
            'Source of Fund Code', 'Source of Fund',
            'Ceiling Type Code', 'Ceiling Type',
            f'{fy_label} Planned Amount',
            f'{fy_label} Approved Amount',
        ]

        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = thin_border
        ws.row_dimensions[1].height = 22

        last_col_letter = get_column_letter(len(headers))

        # ── Data rows (only when records exist) ──
        for row_idx, line in enumerate(summary_lines, 2):
            s1 = line.segment1
            ct = line.budget_ceiling_type_id

            # Resolve Source of Fund segment on this line
            sof = False
            for fname in [f'segment{i}' for i in range(1, 11)]:
                seg = getattr(line, fname, False)
                if seg and seg.plan_id and seg.plan_id.source_of_fund:
                    sof = seg
                    break

            row_data = [
                s1.code if s1 else '',
                s1.name if s1 else '',
                sof.code if sof else '',
                sof.name if sof else '',
                ct.code if ct else '',
                ct.name if ct else '',
                line.planned_amount or 0.0,
                line.approved_amount or 0.0,
            ]

            ws.row_dimensions[row_idx].height = 20

            for col, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                cell.border = thin_border
                if col <= 6:
                    cell.font = locked_font
                    cell.fill = locked_fill
                    cell.alignment = left
                    cell.protection = Protection(locked=True)
                elif col == 7:
                    cell.font = locked_font
                    cell.fill = locked_fill
                    cell.alignment = right
                    cell.number_format = '#,##0.00'
                    cell.protection = Protection(locked=True)
                else:
                    cell.fill = edit_fill
                    cell.alignment = right
                    cell.number_format = '#,##0.00'
                    cell.protection = Protection(locked=False)

        # ── Column widths ──
        for col in ws.columns:
            col_letter = get_column_letter(col[0].column)
            max_length = len(str(col[0].value)) if col[0].value else 0
            for cell in col[1:]:
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except Exception:
                    pass
            ws.column_dimensions[col_letter].width = min(max(max_length + 4, 18), 50)

        ws.auto_filter.ref = f"A1:{last_col_letter}{max(len(summary_lines) + 1, 2)}"
        ws.freeze_panes = 'A2'

        # ── Instructions sheet (keeps data sheet clean) ──
        ws_inst = wb.create_sheet('Instructions')
        ws_inst.column_dimensions['A'].width = 110
        ws_inst.cell(1, 1, 'INSTRUCTIONS').font = Font(bold=True, color='4472C4', size=12)

        if empty_mode:
            instructions = [
                'This template has no existing records. Fill in all columns.',
                'Org Code, Source of Fund Code and Ceiling Type Code must match existing records.',
                'Enter numeric values only in Planned and Approved Amount columns.',
                'Approved Amount must not exceed the Planned Amount in the same row.',
                '',
                f'Data: approved_budget | {self.id} | FY: {fy_label}',
                '(Do not modify or delete the line above — it is used by the importer.)',
            ]
        else:
            instructions = [
                'Enter numeric values only in the highlighted (yellow) Approved Amount column.',
                'Green cells are reference data — do not modify them.',
                'Org Code and Ceiling Type Code must not be changed (used for import matching).',
                'Approved Amount must not exceed the Planned Amount shown in the same row.',
                '',
                f'Data: approved_budget | {self.id} | FY: {fy_label}',
                '(Do not modify or delete the line above — it is used by the importer.)',
            ]
        for i, text in enumerate(instructions, 2):
            ws_inst.cell(i, 1, text)

        # Lock sheet only when there's reference data to protect
        if not empty_mode:
            ws.protection.sheet = True

        wb.active = 0

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        file_data = base64.b64encode(buf.read())

        safe_name = (self.name or 'ApprovedBudget').replace('/', '_')
        fname = f'ApprovedBudget_Summary_{safe_name}.xlsx'

        attachment = self.env['ir.attachment'].create({
            'name': fname,
            'type': 'binary',
            'datas': file_data,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    def action_open_import_summary_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Approved Budget Summary'),
            'res_model': 'approved.budget.summary.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_approved_budget_id': self.id,
            },
        }


class AdvanceBudgetLine(models.Model):
    _name = 'approved.budget.line'
    _description = 'Approved Budget Line'

    approved_budget_id = fields.Many2one(
        'approved.budget',
        string='Advance Budget',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='approved_budget_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='approved_budget_id.currency_id',
        store=True,
        readonly=True,
    )

    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string='Ceiling Type',
    )
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')

    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True},
    )
    planned_amount = fields.Monetary(
        string='Planned Amount',
        currency_field='currency_id',
    )
    advance_amt = fields.Monetary(
        string='Advance Spent',
        currency_field='currency_id',
    )
    approved_amount = fields.Monetary(
        string='Approved Budget',
        currency_field='currency_id',
        store=True,
        readonly=False,
    )

    budget_type = fields.Selection(
        [
            ('revenue', 'Revenue'),
            ('expenditure', 'Expenditure'),
            ('summary', 'Summary'),
        ],
        string='Budget Type',
        required=True,
    )

    budget_percentage = fields.Float(
        string='Budget Percentage',
        required=True,
        default=0.0,
    )

    sub_group_id = fields.Many2one('account.chapter', string='Sub Group')

    # Revenue / Expenditure lines are split out of a summary line and keep a
    # link back to the summary line they were derived from.
    summary_line_id = fields.Many2one(
        'approved.budget.line',
        string='Summary Line',
        ondelete='cascade',
        index=True,
    )
    # Reverse side: the revenue / expenditure lines derived from this summary
    # line. Editing the summary line's amounts propagates to these.
    child_line_ids = fields.One2many(
        'approved.budget.line',
        'summary_line_id',
        string='Derived Lines',
    )

    def write(self, vals):
        res = super().write(vals)
        # Keep the derived revenue / expenditure lines in sync whenever a
        # summary line's amounts change.
        sync_fields = {'approved_amount', 'planned_amount'}
        if sync_fields & set(vals):
            for rec in self:
                if rec.budget_type != 'summary' or not rec.child_line_ids:
                    continue
                child_vals = {}
                if 'approved_amount' in vals:
                    child_vals['approved_amount'] = rec.approved_amount
                if 'planned_amount' in vals:
                    child_vals['planned_amount'] = rec.planned_amount
                if child_vals:
                    rec.child_line_ids.write(child_vals)
        return res

    @api.depends('segment1', 'budget_ceiling_type_id')
    def _compute_display_name(self):
        for rec in self:
            parts = []
            if rec.segment1:
                parts.append(rec.segment1.display_name)
            if rec.budget_ceiling_type_id:
                parts.append(rec.budget_ceiling_type_id.name)
            rec.display_name = ' / '.join(parts) or _('Budget Line')

    @api.constrains('approved_amount', 'planned_amount')
    def _check_approved_amount(self):
        for rec in self:
            planned = rec.planned_amount or 0.0
            if rec.currency_id:
                compare = rec.currency_id.compare_amounts(
                    rec.approved_amount, planned
                )
            else:
                compare = (
                    1 if rec.approved_amount > planned
                    else (-1 if rec.approved_amount < planned else 0)
                )
            if compare > 0:
                raise ValidationError(_(
                    "Approved Budget (%(approved)s) cannot be more than the "
                    "Planned Amount (%(planned)s).",
                    approved=rec.approved_amount,
                    planned=planned,
                ))

    reason_html = fields.Html(string='Remarks')

    def action_open_reason_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Remarks'),
            'res_model': 'approved.budget.line.reason.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_line_id': self.id,
                'default_reason_html': self.reason_html,
                'default_readonly_mode': self.approved_budget_id.state != 'draft',
            },
        }

