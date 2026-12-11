from odoo import api, fields, models


class CashPositionWizard(models.TransientModel):
    _name = 'cash.position.wizard'
    _description = 'Cash Position Dashboard Wizard'

    bank_id = fields.Many2one(
        'res.bank',
        string='Bank',
        help="Leave empty to view all banks, grouped.",
    )

    allowed_journal_ids = fields.Many2many(
        'account.journal',
        compute='_compute_allowed_journal_ids',
        string='Allowed Journals',
    )

    journal_id = fields.Many2one('account.journal', string='Bank', domain="[('id', 'in', allowed_journal_ids)]",)

    allowed_segment1_ids = fields.Many2many('account.analytic.account',
        compute='_compute_allowed_segment1_ids',
        string='Allowed Account Holding Entities',
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Account Holding Entity',
        help="Optional filter to a single entity.",
        domain="[('id', 'in', allowed_segment1_ids)]",
    )

    segment2 = fields.Many2one(
        'account.analytic.account',
        string='Fund Source',
        help="Optional filter to a specific fund source.",
        domain="[('plan_id.segments', '=', 'segment2')]",
    )

    @api.depends('segment1')
    def _compute_allowed_journal_ids(self):
        Journal = self.env['account.journal']

        for wizard in self:
            domain = [('type', '=', 'bank'), ('include_in_cash_position', '=', True)]

            if wizard.segment1:
                domain.append(('segment1', '=', wizard.segment1.id))

            wizard.allowed_journal_ids = Journal.search(domain)

    @api.depends('journal_id')
    def _compute_allowed_segment1_ids(self):
        for wizard in self:
            user_allowed = wizard.env.user.allowed_segment1_ids

            if wizard.journal_id and wizard.journal_id.segment1:
                journal_segment = wizard.journal_id.segment1

                if journal_segment in user_allowed:
                    wizard.allowed_segment1_ids = journal_segment
                else:
                    wizard.allowed_segment1_ids = False
            else:
                wizard.allowed_segment1_ids = user_allowed

    def action_view_cash_position(self):
        """Opens the HTML dashboard client action, passing the filter ids
        directly (not a reference to this wizard record). The wizard is
        transient and the client action's ad-hoc params aren't reliably
        restored across browser navigation, so nothing downstream should
        depend on this specific record still existing later.
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'cash_position_dashboard',
            'name': 'Cash Position',
            'target': 'current',
            'params': {
                'journal_id': self.journal_id.id or False,
                'segment1_id': self.segment1.id or False,
                'segment2_id': self.segment2.id or False,
                'from_wizard': True,
            },
        }

    # TRANSIT

    INTERIM_PAYABLE_FIELD = 'interim_payable_account_id'

    @api.model
    def _get_interim_payable_account(self, company):
        field_name = self.INTERIM_PAYABLE_FIELD
        if field_name not in company._fields:
            return self.env['account.account']
        return company[field_name]

    @api.model
    def _get_transit_balances(self, journals):
        result = dict.fromkeys(journals.ids, 0.0)

        if not journals:
            return result

        interim_accounts = self.env['account.account']
        for company in journals.mapped('company_id'):
            interim_accounts |= self._get_interim_payable_account(company)

        if not interim_accounts:
            return result

        groups = self.env['account.move.line'].read_group(
            domain=[
                ('account_id', 'in', interim_accounts.ids),
                ('journal_id', 'in', journals.ids),
                ('parent_state', '=', 'posted'),
                ('payment_id', '!=', False),
                ('payment_id.is_matched', '=', False),
            ],
            fields=['journal_id', 'balance:sum'],
            groupby=['journal_id'],
            lazy=False,
        )

        for group in groups:
            if group.get('journal_id'):
                result[group['journal_id'][0]] = group.get('balance') or 0.0

        return result

    @api.model
    def get_dashboard_data(self, journal_id=False, segment1_id=False, segment2_id=False):
        """
        Cash Position Dashboard

        Data sources:

            Journal
                |
                +-- default_account_id
                |       -> Account Name
                |       -> Ledger Balance
                |
                +-- Interim Payable lines of unmatched payments
                |       -> In Transit
                |
                +-- segment1
                |       -> Account Holding Entity
                |
                +-- bank_account_id
                        -> Account Number
                        -> Account Type
                        -> Bank
                        -> Branch

        IMPORTANT:
            bank_account_id is NOT used for grouping.
            Journals are grouped ONLY by journal.
        """

        Journal = self.env['account.journal']

        # =========================================================
        # 1. GET BANK JOURNALS
        # =========================================================

        journal_domain = [
            ('type', '=', 'bank'),
            ('include_in_cash_position', '=', True),
        ]

        if journal_id:
            journal_domain.append(
                ('id', '=', journal_id)
            )

        if segment2_id:
            journal_domain.append(
                ('segment2', '=', segment2_id)
            )

        journals = Journal.search(
            journal_domain,
            order='name'
        )

        # =========================================================
        # 2. BUILD JOURNAL -> DEFAULT ACCOUNT PAIRS
        # =========================================================

        journal_account_pairs = []

        for journal in journals:

            account = journal.default_account_id

            if not account:
                continue

            if segment1_id:
                if journal.segment1.id != segment1_id:
                    continue

            journal_account_pairs.append(
                (journal, account)
            )

        # =========================================================
        # 3. GET UNIQUE ACCOUNT IDS
        # =========================================================

        account_ids = list({
            account.id
            for journal, account in journal_account_pairs
        })

        accounts = self.env['account.account'].browse(
            account_ids
        )

        # =========================================================
        # 4. GET LEDGER BALANCES
        # =========================================================

        balances = accounts._get_ledger_balances(
            accounts.ids
        )

        # =========================================================
        # 4b. TRANSIT: GET TRANSIT BALANCES PER JOURNAL
        # =========================================================

        displayed_journals = Journal.browse(
            [journal.id for journal, account in journal_account_pairs]
        )

        transit = self._get_transit_balances(displayed_journals)

        # =========================================================
        # 5. ACCOUNT TYPE LABELS
        # =========================================================

        account_type_field = (
            self.env['res.partner.bank']
            .fields_get(['account_type'])
            .get('account_type', {})
        )

        account_type_labels = dict(
            account_type_field.get('selection') or []
        )

        # =========================================================
        # 6. SERIALIZE ACCOUNT ROW
        # =========================================================

        def serialize(journal, account):

            entity = journal.segment1
            bank_acc = journal.bank_account_id
            bank = bank_acc.bank_id if bank_acc else False

            ledger_balance = balances.get(account.id, 0.0)

            # TRANSIT
            transit_balance = transit.get(journal.id, 0.0)

            return {
                'journal_id': journal.id,
                'journal_name': journal.name or '',

                'account_id': account.id,
                'account_name': account.name or '',

                'fund_source': journal.segment2.name if journal.segment2 else 'Not Specified',

                'entity': entity.name if entity else '',

                'account_number': bank_acc.acc_number if bank_acc else '',

                'account_type': (
                    account_type_labels.get(
                        bank_acc.account_type,
                        bank_acc.account_type or '',
                    )
                    if bank_acc
                    else ''
                ),

                'bank_name': bank.name if bank else '',

                'branch': bank_acc.branch_name if bank_acc else '',

                'ledger_balance': ledger_balance,

                # TRANSIT: new key
                'transit_balance': transit_balance,

                # No bank reconciliation/integration source yet.
                'bank_balance': None,
                'timestamp': False,
            }

        # =========================================================
        # 7. GROUP ONLY BY JOURNAL
        #
        # NOTE: the loop variable is `jid`, not `journal_id`.
        # Reusing `journal_id` here overwrote the method argument,
        # so step 10 returned the LAST journal's name as the filter
        # even when no journal filter was selected.
        # =========================================================

        groups = {}

        for journal, account in journal_account_pairs:

            jid = journal.id

            if jid not in groups:
                groups[jid] = {
                    'journal_id': journal.id,
                    'journal_name': journal.name or '',
                    'accounts': [],
                    'subtotal': 0.0,
                    'transit_subtotal': 0.0,
                }

            account_data = serialize(journal, account)

            groups[jid]['accounts'].append(account_data)

            groups[jid]['subtotal'] += account_data['ledger_balance']
            groups[jid]['transit_subtotal'] += account_data['transit_balance']

        # =========================================================
        # 8. SORT JOURNALS
        # =========================================================

        groups_list = sorted(
            groups.values(),
            key=lambda group: group['journal_name']
        )

        # =========================================================
        # 9. GRAND TOTALS
        # =========================================================

        grand_total = sum(
            group['subtotal']
            for group in groups_list
        )

        # TRANSIT
        transit_total = sum(
            group['transit_subtotal']
            for group in groups_list
        )

        # =========================================================
        # 10. GENERAL INFORMATION
        # =========================================================

        currency_name = (
            self.env.company.currency_id.name
            or ''
        )

        # Date + time in the user's timezone (set on the user's preferences)
        as_of_date = fields.Datetime.context_timestamp(
            self, fields.Datetime.now()
        ).strftime('%d %b %Y %I:%M %p')

        selected_journal = (
            Journal.browse(journal_id)
            if journal_id
            else Journal
        )

        selected_entity = (
            self.env['account.analytic.account'].browse(segment1_id)
            if segment1_id
            else self.env['account.analytic.account']
        )

        # =========================================================
        # 11. RETURN DATA
        # =========================================================

        return {
            'grouped': True,
            'rows': [],
            'groups': groups_list,

            'grand_total': grand_total,

            'transit_total': transit_total,

            'currency_name': currency_name,
            'as_of_date': as_of_date,

            'journal_name': selected_journal.name if journal_id else '',
            'entity_name': selected_entity.name if segment1_id else '',
        }

    @api.model
    def get_dashboard_datas(self, bank_id=False, segment1_id=False, segment2_id=False):
        """Stateless: takes filter ids directly rather than reading them
        off self, so the dashboard, the xlsx export, and the PDF report
        can all call this the same way without needing one particular
        wizard record to still be around.
        """
        domain = [('bank_account_id', '!=', False)]
        if bank_id:
            domain.append(('bank_account_id.bank_id', '=', bank_id))
        if segment1_id:
            domain.append(('bank_account_id.analytic_account_id', '=', segment1_id))

        Journal = self.env['account.journal']

        if segment2_id:
            journals_for_fund = Journal.search([('segment2', '=', segment2_id)])
            allowed_bank_ids = journals_for_fund.mapped('bank_account_id').ids
            domain.append(('bank_account_id', 'in', allowed_bank_ids))

        accounts = self.env['account.account'].search(domain)
        balances = accounts._get_ledger_balances(accounts.ids)

        bank_accounts = accounts.mapped('bank_account_id')
        journals = Journal.search([('bank_account_id', 'in', bank_accounts.ids)])
        bank_to_journal = {j.bank_account_id.id: j for j in journals if j.bank_account_id}

        account_type_labels = dict(
            self.env['res.partner.bank'].fields_get(['account_type'])['account_type']['selection']
        )

        def serialize(acc):
            bank_acc = acc.bank_account_id
            journal = bank_to_journal.get(bank_acc.id)
            fund_source = journal.segment2.name if (journal and journal.segment2) else 'Not Specified'
            return {
                'account_id': acc.id,
                'entity': bank_acc.analytic_account_id.name or '',
                'fund_source': fund_source,
                'account_name': acc.name or '',
                'account_number': bank_acc.acc_number or '',
                'account_type': account_type_labels.get(
                    bank_acc.account_type, bank_acc.account_type or ''
                ),
                'bank_name': bank_acc.bank_id.name or '',
                'branch': bank_acc.branch_name or '',
                'ledger_balance': balances.get(acc.id, 0.0),
                'bank_balance': None,
                'timestamp': False,
            }

        grand_total = sum(balances.values())
        currency_name = self.env.company.currency_id.name or ''
        # Date + time in the user's timezone (set on the user's preferences)
        as_of_date = fields.Datetime.context_timestamp(
            self, fields.Datetime.now()
        ).strftime('%d %b %Y %I:%M %p')

        bank = self.env['res.bank'].browse(bank_id) if bank_id else self.env['res.bank']
        entity = (
            self.env['account.analytic.account'].browse(segment1_id)
            if segment1_id else self.env['account.analytic.account']
        )

        base = {
            'grand_total': grand_total,
            'currency_name': currency_name,
            'as_of_date': as_of_date,
            'bank_name': bank.name or '',
            'entity_name': entity.name or '',
        }

        if bank_id:
            return {
                'grouped': False,
                'rows': [serialize(a) for a in accounts],
                'groups': [],
                **base,
            }

        groups = []
        banks = accounts.mapped('bank_account_id.bank_id').sorted('name')
        for b in banks:
            bank_accounts = accounts.filtered(
                lambda a, bb=b: a.bank_account_id.bank_id == bb
            )
            groups.append({
                'bank_id': b.id,
                'bank_name': b.name,
                'accounts': [serialize(a) for a in bank_accounts],
                'subtotal': sum(balances.get(a.id, 0.0) for a in bank_accounts),
            })

        return {
            'grouped': True,
            'rows': [],
            'groups': groups,
            **base,
        }