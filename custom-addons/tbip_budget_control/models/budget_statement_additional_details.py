import json
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class BudgetStatementAdditionalDetails(models.Model):
    _name = "budget.statement.additional.details"
    _description = "Budget Statement Additional Details"

    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )

    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        readonly=True,
    )

    budget_statement_id = fields.Many2one(
        'budget.statement',
        string="Budget Statement",
        required=True,
        ondelete='cascade',
        index=True,
    )

    fiscal_year_id = fields.Many2one(
        related="budget_statement_id.fiscal_year_id",
    )

    year_type = fields.Selection([
        ('current', 'Current'),
        ('plus_1', 'FY+1'),
        ('plus_2', 'FY+2'),
    ], required=True, default='current')

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment1_domain = fields.Char(compute="_compute_segment1_domain")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    account_id = fields.Many2one(
        'account.account',
        string="Account",
        context={'show_parent_account': True},
    )
    account_domain = fields.Char(compute="_compute_account_domain")

    # Requested
    current_year_approved = fields.Monetary(string="Current Year Requested")
    plus_1_approved = fields.Monetary(string="FY+1 Requested")
    plus_2_approved = fields.Monetary(string="FY+2 Requested")

    # Approved
    current_year_approved_final = fields.Monetary(string="Current Year Approved")
    plus_1_approved_final = fields.Monetary(string="FY+1 Approved")
    plus_2_approved_final = fields.Monetary(string="FY+2 Approved")

    # Granted amounts (consolidation only): the operator enters how much of this
    # line is granted from each fund, looking at the available fund balances.
    granted_from_reserve = fields.Monetary(string="Granted from Reserve Fund")
    granted_from_govt = fields.Monetary(string="Granted from Govt Priority Fund")

    # Dynamic labels
    label_current_year_approved = fields.Char(compute="_compute_fy_labels")
    label_plus_1_approved = fields.Char(compute="_compute_fy_labels")
    label_plus_2_approved = fields.Char(compute="_compute_fy_labels")
    label_current_year_approved_final = fields.Char(compute="_compute_fy_labels")
    label_plus_1_approved_final = fields.Char(compute="_compute_fy_labels")
    label_plus_2_approved_final = fields.Char(compute="_compute_fy_labels")

    is_selected = fields.Boolean(string="Select", default=False)

    sub_group_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        compute='_compute_sub_group_id',
        store=True,
    )
 
    @api.depends('account_id', 'account_id.account_chapter_id')
    def _compute_sub_group_id(self):
        for line in self:
            account = line.account_id.with_context(
                show_parent_account=True
            ).sudo() if line.account_id else False
 
            line.sub_group_id = (
                account.account_chapter_id
                if account and account.account_chapter_id
                else False
            )

    @api.depends('year_type', 'fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            bp = rec.year_type
            year = None

            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            if bp == 'current':
                rec.label_current_year_approved       = _("%s Requested Amount", year)     if year else _("FY Requested Amount")
                rec.label_plus_1_approved             = _("%s Requested Amount", year + 1) if year else _("FY+1 Requested Amount")
                rec.label_plus_2_approved             = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_current_year_approved_final = _("%s Requested Amount", year)     if year else _("FY Requested Amount")
                rec.label_plus_1_approved_final       = _("%s Approved Amount",  year + 1) if year else _("FY+1 Approved Amount")
                rec.label_plus_2_approved_final       = _("%s Approved Amount",  year + 2) if year else _("FY+2 Approved Amount")

            elif bp == 'plus_1':
                rec.label_current_year_approved       = _("%s Requested Amount", year + 1) if year else _("FY+1 Requested Amount")
                rec.label_plus_1_approved             = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_plus_2_approved             = _("%s Requested Amount", year + 3) if year else _("FY+3 Requested Amount")
                rec.label_current_year_approved_final = _("%s Requested Amount", year + 1) if year else _("FY+1 Requested Amount")
                rec.label_plus_1_approved_final       = _("%s Approved Amount",  year + 2) if year else _("FY+2 Approved Amount")
                rec.label_plus_2_approved_final       = _("%s Approved Amount",  year + 3) if year else _("FY+3 Approved Amount")

            elif bp == 'plus_2':
                rec.label_current_year_approved       = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_plus_1_approved             = _("%s Requested Amount", year + 3) if year else _("FY+3 Requested Amount")
                rec.label_plus_2_approved             = _("%s Requested Amount", year + 4) if year else _("FY+4 Requested Amount")
                rec.label_current_year_approved_final = _("%s Requested Amount", year + 2) if year else _("FY+2 Requested Amount")
                rec.label_plus_1_approved_final       = _("%s Approved Amount",  year + 3) if year else _("FY+3 Approved Amount")
                rec.label_plus_2_approved_final       = _("%s Approved Amount",  year + 4) if year else _("FY+4 Approved Amount")

            else:
                rec.label_current_year_approved       = _("Current Requested")
                rec.label_plus_1_approved             = _("FY+1 Requested")
                rec.label_plus_2_approved             = _("FY+2 Requested")
                rec.label_current_year_approved_final = _("Current Requested")
                rec.label_plus_1_approved_final       = _("FY+1 Approved")
                rec.label_plus_2_approved_final       = _("FY+2 Approved")

    @api.depends('budget_statement_id.segment1')
    def _compute_segment1_domain(self):
        for rec in self:
            parent = rec.budget_statement_id.segment1
            if parent:
                rec.segment1_domain = str([
                    '|',
                    ('id', '=', parent.id),
                    ('id', 'child_of', parent.id),
                    ('block_entries', '=', False),
                ])
            else:
                rec.segment1_domain = str([('block_entries', '=', False)])

    @api.depends('budget_statement_id', 'company_id')
    def _compute_account_domain(self):
        for rec in self:
            rec.account_domain = json.dumps([('deprecated', '=', False)])

    @api.constrains(
        'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
        'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
        'budget_statement_id', 'year_type', 'account_id',
    )
    def _check_unique_segments_account(self):
        for rec in self:
            domain = [
                ('id', '!=', rec.id),
                ('budget_statement_id', '=', rec.budget_statement_id.id),
                ('year_type', '=', rec.year_type),
                ('account_id', '=', rec.account_id.id),
            ]
            for i in range(1, 11):
                domain.append((f'segment{i}', '=', rec[f'segment{i}'].id))
            if self.search_count(domain):
                raise ValidationError(_(
                    "A record already exists with the same Segment combination."
                ))

    @api.constrains('granted_from_reserve', 'granted_from_govt')
    def _check_granted_within_balance(self):
        for rec in self:
            stmt = rec.budget_statement_id
            if not stmt or stmt.menu_category not in (
                    'state_recurrent_consolidated', 'state_capital_consolidated'):
                continue

            total_reserve = sum(
                stmt.additional_details_ids.mapped('granted_from_reserve'))
            if total_reserve > stmt.reserve_fund_balance:
                raise ValidationError(_(
                    "Total 'Granted from Reserve Fund' (%(granted)s) cannot exceed "
                    "the available Reserve Fund Balance (%(balance)s)."
                ) % {'granted': total_reserve, 'balance': stmt.reserve_fund_balance})

            if stmt.menu_category == 'state_capital_consolidated':
                total_govt = sum(
                    stmt.additional_details_ids.mapped('granted_from_govt'))
                if total_govt > stmt.govt_reserve_fund_balance:
                    raise ValidationError(_(
                        "Total 'Granted from Govt Priority Fund' (%(granted)s) cannot "
                        "exceed the available Govt Priority Fund Balance (%(balance)s)."
                    ) % {'granted': total_govt,
                         'balance': stmt.govt_reserve_fund_balance})