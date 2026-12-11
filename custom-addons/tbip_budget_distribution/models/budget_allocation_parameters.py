from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class BudgetAllocationParameters(models.Model):
    _name = 'budget.allocation.parameters'
    _description = 'Budget Allocation Parameters'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'fiscal_year_id desc, id desc'

    name = fields.Char(
        string='Reference',
        compute='_compute_name',
        store=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )
    # Sub chapters only (parent != False). Used to filter which accounts the
    # "Load Accounts" button pulls in.
    account_chapter_ids = fields.Many2many(
        'account.chapter',
        'budget_alloc_params_chapter_rel',
        'params_id',
        'chapter_id',
        string='Account Chapters',
        domain=[('parent_id', '!=', False)],
    )
    line_ids = fields.One2many(
        'budget.allocation.parameters.line',
        'parameters_id',
        string='Lines',
    )
    line_count = fields.Integer(
        string='Lines',
        compute='_compute_line_count',
    )

    # _sql_constraints = [
    #     ('fiscal_year_uniq', 'unique(fiscal_year_id)',
    #      'Budget allocation parameters already exist for this fiscal year.'),
    # ]

    @api.model_create_multi
    def create(self, vals_list):
        # Hard block: an approved.budget for the chosen fiscal year must exist
        # and be in the 'approved' state before these parameters can be created.
        fy_ids = {v['fiscal_year_id'] for v in vals_list if v.get('fiscal_year_id')}
        if fy_ids:
            approved_fys = set(self.env['approved.budget'].search([
                ('fiscal_year_id', 'in', list(fy_ids)),
                ('state', '=', 'approved'),
            ]).mapped('fiscal_year_id').ids)
            missing = fy_ids - approved_fys
            if missing:
                fys = self.env['account.fiscal.year'].browse(list(missing))
                raise ValidationError(_(
                    "The Approved Budget for fiscal year '%s' is not in the "
                    "'Approved' state. You cannot create Budget Allocation "
                    "Parameters until it is approved."
                ) % ", ".join(fys.mapped('display_name')))
        return super().create(vals_list)

    @api.depends('fiscal_year_id')
    def _compute_name(self):
        for rec in self:
            rec.name = _('Allocation Parameters - %s') % (
                rec.fiscal_year_id.display_name or _('New'))

    @api.depends('line_ids')
    def _compute_line_count(self):
        # read_group keeps this cheap even with thousands of lines.
        data = self.env['budget.allocation.parameters.line'].read_group(
            [('parameters_id', 'in', self.ids)],
            ['parameters_id'], ['parameters_id'])
        counts = {d['parameters_id'][0]: d['parameters_id_count'] for d in data}
        for rec in self:
            rec.line_count = counts.get(rec.id, 0)

    def action_load_accounts(self):
        """Replace all lines with one line per matching account.

        Filtering: always excludes system-defined accounts and accounts without a
        sub group. If chapters are selected, further restricts to accounts whose
        Sub Group (account_chapter_id) is any descendant of the selected chapters;
        if none are selected, fetches all remaining (non-system, sub-grouped)
        accounts.

        """
        self.ensure_one()

        # Base filters: never system-defined accounts, and must have a sub group.
        account_domain = [
            ('system_defined', '=', False),
            ('account_chapter_id', '!=', False),
        ]
        if self.account_chapter_ids:
            # child_of expands each selected parent to all its descendants in
            # one query (set membership, O(n) filtering downstream).
            chapter_ids = self.env['account.chapter'].search(
                [('id', 'child_of', self.account_chapter_ids.ids)]
            ).ids
            account_domain.append(('account_chapter_id', 'in', chapter_ids))

        accounts = self.env['account.account'].search_read(
            account_domain,
            ['id', 'account_budget_type', 'account_allocation_method',
            'account_periodicity', 'allocation_percentage'],
            order='code',
        )
        if not accounts:
            raise UserError(_('No accounts found for the selected chapters.'))

        self.line_ids.unlink()
        vals = [{
            'parameters_id': self.id,
            'account_id': acc['id'],
            'account_budget_type': acc['account_budget_type'],
            'account_allocation_method': acc['account_allocation_method'],
            'account_periodicity': acc['account_periodicity'],
            'allocation_percentage': acc['allocation_percentage'],
        } for acc in accounts]
        self.env['budget.allocation.parameters.line'].create(vals)
        return True


    def action_update_to_all_accounts(self):
        """Push each line's allocation parameters back onto its account.

        Lines sharing an identical set of values are written in a single
        batched write() (grouped by value-signature), so even a few thousand
        lines resolve into a handful of writes instead of one per account.
        """
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_('Parameters must be approved before updating accounts.'))
        if not self.line_ids:
            raise UserError(_('There are no lines to update.'))

        fields_to_push = (
            'account_budget_type',
            'account_allocation_method',
            'allocation_percentage',
            'account_periodicity',
            'account_budget_allocation_status',
        )

        # Group account ids by their identical value-set -> one write per group.
        grouped = {}
        for line in self.line_ids:
            if not line.account_id:
                continue
            vals = {f: line[f] for f in fields_to_push}
            key = tuple(vals[f] for f in fields_to_push)
            grouped.setdefault(key, (vals, []))[1].append(line.account_id.id)

        account_model = self.env['account.account']
        updated = 0
        for vals, account_ids in grouped.values():
            account_model.browse(account_ids).write(vals)
            updated += len(account_ids)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Accounts Updated'),
                'message': _('%s account(s) updated successfully.') % updated,
                'type': 'success',
                'sticky': False,
            },
        }


class BudgetAllocationParametersLine(models.Model):
    _name = 'budget.allocation.parameters.line'
    _description = 'Budget Allocation Parameters Line'
    _order = 'account_id'

    parameters_id = fields.Many2one(
        'budget.allocation.parameters',
        string='Parameters',
        required=True,
        ondelete='cascade',
        index=True,
    )
    account_id = fields.Many2one(
        'account.account',
        string='Account',
        required=True,
        context={'show_parent_account': True},
    )
    sub_group_id = fields.Many2one(
        'account.chapter',
        string='Sub Group',
        related='account_id.account_chapter_id',
        store=True,
    )
    # Allocation parameter fields — selections reused verbatim from
    # account.account so the options stay identical in one place.
    account_budget_type = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_budget_type'].selection,
        string='Allocation Type',
    )
    account_allocation_method = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_allocation_method'].selection,
        string='Allocation Method',
    )
    allocation_percentage = fields.Float(
        string='Allocation Percentage',
        digits=(16, 2),
    )
    account_periodicity = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_periodicity'].selection,
        string='Periodicity',
    )
    account_budget_allocation_status = fields.Selection(
        selection=lambda self: self.env['account.account']._fields['account_budget_allocation_status'].selection,
        string='Budget Allocation Status',
        default='active',
    )
