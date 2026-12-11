from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    bank_account_id = fields.Many2one(
        'res.partner.bank',
        string='Linked Bank Account',
        help="The treasury/bank account whose ledger balance this GL "
             "account represents. Entity, account type, and branch are "
             "read from this linked record, not stored on account.account. "
             "Only accounts linked here appear on the Cash Position Dashboard.",
    )

    allow_manual_other_commitment = fields.Boolean(
        string='Allow Manual Other Expenditure Commitment',
        default=False,
        help="Enable this option if this Chart of Account (CoA) can be "
             "used for manual entry in Other Expenditure Commitments. "
             "Only accounts with this option enabled will be available "
             "when users create manual commitments.",
    )

    is_other_expenditure = fields.Boolean(
        string='Other Expenditure',
        default=False,
        help="If checked, this account gets an Other Expenditure commitment "
             "plan, created and approved automatically when the Budget "
             "Distribution is approved, as for Salary & Allowances. The flag "
             "can also be set on the account's Group or Sub Group.",
    )

    acp_planning_method_expenditure = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
        ('commitment', 'Commitment-Based'),
    ], string='Expenditure Planning Method', tracking=True, help="Checked first. If not set, the parent account's is used, then the account's Sub Group, its Group and the plan's Organisation.")

    acp_planning_trend_years_expenditure = fields.Integer(
        string='Trend Years (Expenditure)', default=1, tracking=True
    )

    acp_planning_growth_rate_expenditure = fields.Float(
        string='Growth Rate (Expenditure)', digits=(5, 4), tracking=True,
        help="Added to the previous years' average on Trend-Based lines. "
             "E.g. 10% plans 10% more than the average.",
    )

    acp_planning_method_revenue = fields.Selection([
        ('manual', 'Manual'),
        ('equal_distribution', 'Equal Distribution'),
        ('previous_year', 'Trend-Based'),
    ], string='Revenue Planning Method', tracking=True, help="Checked first. If not set, the parent account's is used, then the account's Sub Group, its Group and the plan's Organisation.")

    acp_planning_trend_years_revenue = fields.Integer(
        string='Trend Years (Revenue)', default=1, tracking=True
    )

    acp_planning_growth_rate_revenue = fields.Float(
        string='Growth Rate (Revenue)', digits=(5, 4), tracking=True,
        help="Added to the previous years' average on Trend-Based lines. "
             "E.g. 10% plans 10% more than the average.",
    )

    def _get_effective_acp_planning(self, kind, organisation=None):
        """(method, trend years, growth rate) for kind 'expenditure' or 'revenue'.

        Looked up in order: the account and its parent accounts, the account's
        Sub Group, its Group, then the Organisation (the Annual Cash Plan
        header's Segment 1, account.analytic.account). The first one that
        sets a method gives it, with its own Trend Years and Growth Rate.
        Equal Distribution when none does."""
        self.ensure_one()
        method_field = f'acp_planning_method_{kind}'
        years_field = f'acp_planning_trend_years_{kind}'
        growth_field = f'acp_planning_growth_rate_{kind}'
        current = self
        while current:
            if current[method_field]:
                return current[method_field], current[years_field] or 1, current[growth_field]
            if hasattr(current, 'parent_id') and current.parent_id:
                current = current.parent_id
            else:
                break
        for source in (self.account_chapter_id, self.chapter_group_id, organisation):
            if source and method_field in source._fields and source[method_field]:
                return source[method_field], source[years_field] or 1, source[growth_field]
        return 'equal_distribution', 1, 0.0

    def _get_effective_acp_planning_method_expenditure(self, organisation=None):
        return self._get_effective_acp_planning('expenditure', organisation)[0]

    def _get_effective_acp_planning_method_revenue(self, organisation=None):
        return self._get_effective_acp_planning('revenue', organisation)[0]

    def _is_salary_allowance_account(self):
        self.ensure_one()
        return bool(
            (self.account_chapter_id and self.account_chapter_id.is_salary_allowance)
            or (self.chapter_group_id and self.chapter_group_id.is_salary_allowance)
    )

    def _is_other_expenditure_account(self):
        """Flagged Other Expenditure on the account, its Sub Group or its
        Group - and not a Salary & Allowance account (salary wins)."""
        self.ensure_one()
        if self._is_salary_allowance_account():
            return False
        return bool(
            self.is_other_expenditure
            or (self.account_chapter_id and self.account_chapter_id.is_other_expenditure)
            or (self.chapter_group_id and self.chapter_group_id.is_other_expenditure)
        )
    
    def _get_ledger_balances(self, account_ids):
        """Return {account_id: balance} = current running balance (all
        posted entries to date) for each account.

        Cash/bank accounts are balance-sheet accounts, not P&L accounts,
        so there is no fiscal-year reset here - this is a cumulative
        balance as of today, not a period total.

        :param account_ids: list of account.account ids to compute for
        """
        if not account_ids:
            return {}

        domain = [
            ('account_id', 'in', account_ids),
            ('parent_state', '=', 'posted'),
            ('date', '<=', fields.Date.today()),
        ]
        grouped = self.env['account.move.line']._read_group(
            domain, groupby=['account_id'], aggregates=['balance:sum']
        )
        return {account.id: balance for account, balance in grouped}