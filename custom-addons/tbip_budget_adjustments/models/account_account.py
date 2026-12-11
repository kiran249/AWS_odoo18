from odoo import api, fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    max_increase_percent = fields.Float(
        string='Maximum Budget Increase (%)',
        digits=(16, 2),
        help='Maximum percentage by which the distributed budget of this '
             'account may be increased during a budget adjustment '
             '(receiving items).',
    )
    max_reduction_percent = fields.Float(
        string='Maximum Budget Reduction (%)',
        digits=(16, 2),
        help='Maximum percentage by which the distributed budget of this '
             'account may be reduced during a budget adjustment '
             '(giving items).',
    )
    # Self-referential Many2many sharing one relation table. The "TO" side is
    # the source of truth (maintained on the giving account); the "FROM" side
    # reads the same table from the opposite end, so it mirrors automatically.
    # Setting TO = [C, D] on account A makes A appear in the FROM field of both
    # C and D.
    adjustment_to_ids = fields.Many2many(
        'account.account',
        relation='account_budget_adjustment_rel',
        column1='from_account_id',
        column2='to_account_id',
        string='Budget Adjustment TO',
        help='Accounts this account may fund during a budget adjustment '
             '(this account gives, the listed accounts receive).',
    )
    adjustment_from_ids = fields.Many2many(
        'account.account',
        relation='account_budget_adjustment_rel',
        column1='to_account_id',
        column2='from_account_id',
        string='Budget Adjustment FROM',
        help='Accounts that may fund this account during a budget adjustment. '
             'Derived automatically from the TO mapping on the giving '
             'accounts.',
    )
    has_adjustment_to = fields.Boolean(
        string='Has Budget Adjustment TO',
        compute='_compute_has_adjustment_to',
        store=True,
        help='True when this account has at least one Budget Adjustment TO '
             'mapping. Used to filter selectable accounts on the FROM tab.',
    )
    has_adjustment_from = fields.Boolean(
        string='Has Budget Adjustment FROM',
        compute='_compute_has_adjustment_from',
        search='_search_has_adjustment_from',
        help='True when this account has at least one Budget Adjustment FROM '
             'mapping (some account funds it). Used to filter selectable '
             'accounts on the 1st tab.',
    )

    @api.depends('adjustment_to_ids')
    def _compute_has_adjustment_to(self):
        for account in self:
            account.has_adjustment_to = bool(account.adjustment_to_ids)

    @api.depends('adjustment_from_ids')
    def _compute_has_adjustment_from(self):
        for account in self:
            account.has_adjustment_from = bool(account.adjustment_from_ids)

    def _search_has_adjustment_from(self, operator, value):
        # FROM is the mirror side of the shared relation table, so it is never
        # written directly - query the relation table instead of relying on a
        # stored value. An account has a FROM mapping when it appears as
        # to_account_id (i.e. some from_account_id funds it).
        self.env.cr.execute(
            'SELECT DISTINCT to_account_id FROM account_budget_adjustment_rel '
            'WHERE to_account_id IS NOT NULL'
        )
        ids = [row[0] for row in self.env.cr.fetchall()]
        want_true = (operator == '=' and value) \
            or (operator == '!=' and not value)
        return [('id', 'in', ids)] if want_true else [('id', 'not in', ids)]
