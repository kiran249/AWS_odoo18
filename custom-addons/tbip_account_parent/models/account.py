import ast

from odoo import api, fields, models
from odoo.osv import expression


class AccountAccount(models.Model):
    _inherit = "account.account"

    # @api.depends_context('company')
    # @api.depends('code')
    # def _compute_account_root(self):
    # 	for record in self:
    # 		if record.account_type != 'view':
    # 			record.root_id = self.env['account.root']._from_account_code(record.code)
    # 		else:
    # 			record.root_id = False
    #
    # def _search_account_root(self, operator, value):
    # 	if operator in ['=', 'child_of']:
    # 		root = self.env['account.root'].browse(value)
    # 		return [('code', '=like', root.name + (
    # 			'' if operator == '=' and not root.parent_id else '%'))]
    # 	raise NotImplementedError

    def action_open_journal_items(self):
        self.ensure_one()
        base_context = {
            'show_parent_account': True,
            'search_default_posted': 1,
        }
        if self.account_type == 'view':
            children = self.child_ids
            all_children = children
            while children:
                children = children.mapped('child_ids')
                all_children |= children
            leaf_accounts = all_children.filtered(lambda a: a.account_type != 'view')

            return {
                'name': 'Journal Items',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move.line',
                'view_mode': 'list,form',
                'domain': [('account_id', 'in', leaf_accounts.ids)],
                'context': base_context,
            }
        return {
            'name': 'Journal Items',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'context': dict(base_context, search_default_account_id=[self.id]),
        }
    
    @api.depends_context('company')
    def _compute_current_balance(self):

        print("self.ids--------------------", self.ids)
        # Collect all descendant IDs for view accounts
        all_account_ids = set(self.ids)

        # print("all_account_ids--------------------", all_account_ids)

        for record in self.filtered(lambda a: a.account_type == 'view'):
            children = record.child_ids
            while children:
                all_account_ids.update(children.ids)
                children = children.mapped('child_ids')
        
        # print("all_account_ids--------------------", all_account_ids)
        # Single query for all relevant accounts
        balances = {
            account.id: balance
            for account, balance in self.env['account.move.line']._read_group(
                domain=[
                    ('account_id', 'in', list(all_account_ids)),
                    ('parent_state', '=', 'posted'),
                    ('company_id', 'child_of', self.env.company.id),
                ],
                groupby=['account_id'],
                aggregates=['balance:sum'],
            )
        }

        for record in self:
            if record.account_type != 'view':
                record.current_balance = balances.get(record.id, 0)
            else:
                children = record.child_ids
                all_children = children
                while children:
                    children = children.mapped('child_ids')
                    all_children |= children
                leaf_accounts = all_children.filtered(lambda a: a.account_type != 'view')
                record.current_balance = sum(balances.get(lid, 0) for lid in leaf_accounts.ids)

    @api.depends(
        'move_line_ids', 'move_line_ids.amount_currency',
        'move_line_ids.debit', 'move_line_ids.credit')
    @api.depends_context('target_currency_id', 'show_initial_balance', 'company')
    def compute_values(self):
        company_dict = {}
        target_currency = False
        if self._context.get('target_currency_id', False):
            target_currency = self.env['res.currency'].browse(
                self._context['target_currency_id'])
        for account in self:
            sub_accounts = self.with_context({'show_parent_account': True}).search(
                [('id', 'child_of', [account.id])])
            balance = 0.0
            credit = 0.0
            debit = 0.0
            initial_balance = 0.0
            initial_deb = 0.0
            initial_cre = 0.0
            context = dict(self._context)
            context.update({'account_ids': sub_accounts})
            ml = self.env['account.move.line'].with_context(context)
            tables, where_clause, where_params = ml._query_get()
            query1 = (
                         'SELECT account_move_line.debit, account_move_line.credit, '
                         'account_move_line.date,account_move_line.company_id FROM '
                     ) + tables + 'WHERE' + where_clause
            self.env.cr.execute(query1, tuple(where_params))
            for deb, cre, date, company_id in self.env.cr.fetchall():
                if company_id not in company_dict:
                    company_dict[company_id] = self.env['res.company'].browse(
                        company_id)
                if target_currency:
                    deb = company_dict[company_id].currency_id._convert(
                        deb, target_currency, company_dict[company_id], date)
                    cre = company_dict[company_id].currency_id._convert(
                        cre, target_currency, company_dict[company_id], date)

                balance += deb - cre
                credit += cre
                debit += deb
            account.balance = balance
            account.credit = credit
            account.debit = debit
            if context.get('show_initial_balance'):
                context.update({'initial_bal': True})
                ml = self.env['account.move.line'].with_context(context)
                tables, where_clause, where_params = ml._query_get()
                query2 = (
                             'SELECT account_move_line.debit, account_move_line.credit, '
                             'account_move_line.date, account_move_line.company_id FROM '
                         ) + tables + 'WHERE' + where_clause
                self.env.cr.execute(query2, tuple(where_params))
                for deb, cre, date, company_id in self.env.cr.fetchall():
                    if company_id not in company_dict:
                        company_dict[company_id] = self.env['res.company'].browse(
                            company_id)
                    if target_currency:
                        deb = company_dict[company_id].currency_id._convert(
                            deb, target_currency, company_dict[company_id], date)
                        cre = company_dict[company_id].currency_id._convert(
                            cre, target_currency, company_dict[company_id], date)
                    initial_cre += cre
                    initial_deb += deb
                initial_balance += initial_deb - initial_cre
                account.initial_balance = initial_balance
            else:
                account.initial_balance = 0

    account_type = fields.Selection(
        selection_add=[('view', 'View')], ondelete={'view': 'cascade'})
    internal_group = fields.Selection(
        selection_add=[('view', 'View')], ondelete={'view': 'cascade'})
    move_line_ids = fields.One2many(
        'account.move.line', 'account_id',
        'Journal Entry Lines')
    balance = fields.Float(compute="compute_values", digits=(16, 4), string='Balance')
    credit = fields.Float(compute="compute_values", digits=(16, 4), string='Credit')
    debit = fields.Float(compute="compute_values", digits=(16, 4), string='Debit')
    parent_id = fields.Many2one(
        'account.account', 'Parent Account', ondelete="set null",

    )
    child_ids = fields.One2many(
        'account.account', 'parent_id', 'Child Accounts')
    coa_level = fields.Integer(
        string='COA Level',
        index=True,
        copy=False,
        help="Depth in the COA hierarchy. Root = 1. Populated by the "
             "'Recompute COA Levels' server action and on structural changes; "
             "not computed at install/upgrade or on read.",
    )
    # parent_path = fields.Char(index=True) # removed because of fetch() resetting
    # context resuting in errors
    initial_balance = fields.Float(
        compute="compute_values", digits=(16, 4), string='Initial Balance')

    # _parent_name = "parent_id"
    # _parent_store = True
    # _parent_order = 'code, name'
    # _order = 'code, id'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if self._should_auto_recompute_coa_level():
            self.env['account.account'].action_recompute_coa_levels()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'parent_id' in vals and self._should_auto_recompute_coa_level():
            self.env['account.account'].action_recompute_coa_levels()
        return res

    def unlink(self):
        res = super().unlink()
        if self._should_auto_recompute_coa_level():
            self.env['account.account'].action_recompute_coa_levels()
        return res

    @api.model
    def _should_auto_recompute_coa_level(self):
        # Do not auto-recompute while modules are installing/upgrading (the
        # registry is not ready and reads hit record rules -> crash), and allow
        # callers to opt out for bulk operations via context to avoid running
        # the full recompute once per row.
        if self.env.context.get('skip_coa_level_recompute'):
            return False
        if getattr(self.env.registry, 'loaded', True) is False:
            return False
        module_loading = self.env.context.get('module') or \
            self.env.context.get('install_mode') or \
            self.env.context.get('install_module')
        return not module_loading

    @api.model
    def action_recompute_coa_levels(self):
        """Bulk (re)compute coa_level for the whole chart in a single O(n) pass.

        Reads the id->parent_id map once, memoises each node's depth so no
        ancestor chain is walked twice, then writes back grouped by level
        (~depth UPDATEs, not one per row). Raw SQL is used deliberately so the
        _search override that hides 'view' accounts cannot skew the result.
        Individual re-parenting is still handled automatically by the stored
        per row) and only for rows whose value changed. Raw SQL is used
        deliberately: it bypasses both the _search override (which hides 'view'
        accounts) and the account.account record rules (which deny reading
        'view' parents), so nothing here can raise AccessError. coa_level is a
        plain stored field with no compute; this action (and the guarded
        create/write/unlink triggers) are the only things that set it.
        """
        self.env.cr.execute("SELECT id, parent_id FROM account_account")
        parent_of = dict(self.env.cr.fetchall())

        level_of = {}
        for start in parent_of:
            # walk up until we hit a node whose level is already known
            stack = []
            node = start
            while node is not None and node not in level_of:
                if node in stack:            # cycle guard on bad data
                    node = None
                    break
                stack.append(node)
                node = parent_of.get(node)
            base = level_of.get(node, -1)     # unknown/None parent -> 0 (root=1)
            for rid in reversed(stack):
                base += 1
                level_of[rid] = base

        # group ids by level and write only rows that actually changed
        by_level = {}
        for rid, lvl in level_of.items():
            by_level.setdefault(lvl, []).append(rid)

        for lvl, ids in by_level.items():
            self.env.cr.execute(
                "UPDATE account_account SET coa_level = %s "
                "WHERE id = ANY(%s) AND coa_level IS DISTINCT FROM %s",
                (lvl, ids, lvl),
            )

        self.env['account.account'].invalidate_model(['coa_level'])
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'COA Levels',
                'message': '%s accounts recomputed.' % len(level_of),
                'type': 'success',
                'sticky': False,
            },
        }

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None):
        context = self._context or {}
        # updated to search the code too
        new_domain = []
        if domain:
            for arg in domain:
                if (
                        isinstance(arg, (list, tuple)) and arg[0] == 'name' and
                        isinstance(arg[2], str)):
                    new_domain.append('|')
                    new_domain.append(arg)
                    new_domain.append(['code', arg[1], arg[2]])
                else:
                    new_domain.append(arg)
        # one Customer informed an issue that the same args is updated
        # to company causing error So to avoid that args was copied to new
        # variable which solved the issue.
        # print("~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",new_domain,context)
        if not context.get('show_parent_account', False):
            new_domain = expression.AND([[('account_type', '!=', 'view')], new_domain])
            
        # print("##########################################",new_domain)
        return super()._search(
            new_domain, offset=offset, limit=limit, order=order)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.model
    def _query_get(self, domain=None):
        self.check_access('read')

        context = dict(self._context or {})
        domain = domain or []
        if not isinstance(domain, (list, tuple)):
            domain = ast.literal_eval(domain)
        # TODO check the use of include_initial_balance
        date_field = 'date'
        if context.get('aged_balance'):
            date_field = 'date_maturity'
        if context.get('date_to'):
            domain += [(date_field, '<=', context['date_to'])]
        if context.get('date_from'):
            if not context.get('strict_range'):
                domain += [
                    '|', (date_field, '>=', context['date_from']),
                    ('account_id.include_initial_balance', '=', True)]
            elif context.get('initial_bal'):
                domain += [(date_field, '<', context['date_from'])]
            else:
                domain += [(date_field, '>=', context['date_from'])]

        if context.get('journal_ids'):
            domain += [('journal_id', 'in', context['journal_ids'])]

        state = context.get('state')
        if state and state.lower() != 'all':
            domain += [('parent_state', '=', state)]

        if context.get('company_id'):
            domain += [('company_id', '=', context['company_id'])]
        elif context.get('allowed_company_ids'):
            domain += [('company_id', 'in', self.env.companies.ids)]
        else:
            domain += [('company_id', '=', self.env.company.id)]

        if context.get('reconcile_date'):
            domain += [
                '|', ('reconciled', '=', False), '|',
                ('matched_debit_ids.max_date', '>', context['reconcile_date']),
                ('matched_credit_ids.max_date', '>', context['reconcile_date'])]

        if context.get('account_tag_ids'):
            domain += [('account_id.tag_ids', 'in', context['account_tag_ids'].ids)]

        if context.get('account_ids'):
            domain += [('account_id', 'in', context['account_ids'].ids)]

        if context.get('analytic_tag_ids'):
            domain += [('analytic_tag_ids', 'in', context['analytic_tag_ids'].ids)]

        if context.get('analytic_account_ids'):
            domain += [
                ('analytic_account_id', 'in', context['analytic_account_ids'].ids)]

        if context.get('partner_ids'):
            domain += [('partner_id', 'in', context['partner_ids'].ids)]

        if context.get('partner_categories'):
            domain += [
                ('partner_id.category_id', 'in', context['partner_categories'].ids)]

        where_clause = ""
        where_clause_params = []
        tables = ''
        if domain:
            domain.append(('display_type', 'not in', ('line_section', 'line_note')))
            domain.append(('parent_state', '!=', 'cancel'))

            query = self._where_calc(domain)

            # Wrap the query with 'company_id IN (...)' to avoid bypassing company access rights.
            self._apply_ir_rules(query)
            tables, from_params = query.from_clause
            where_clause, where_params = query.where_clause
            where_clause_params = from_params + where_params
        return tables, where_clause, where_clause_params