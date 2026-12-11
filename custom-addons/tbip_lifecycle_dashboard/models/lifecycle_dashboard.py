# -*- coding: utf-8 -*-
import ast
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# The underlying flags on account.analytic.line are is_encumbrance /
# is_commitment (tbip_budget_control). The business vocabulary used on this
# dashboard renames them, so the mapping is pinned here once:
#
#   PO encumbrance          (tbip_purchase_extension) -> Commitment raised
#   bill encumbrance        (tbip_accounting_method)  -> Commitment released
#   bill commitment         (tbip_accounting_method)  -> Obligation raised
#   payment commitment      (tbip_accounting_method)  -> Obligation settled
#
# Types are returned as stable technical keys plus a translated label so the
# client never has to match on English strings.
TYPE_COMMITMENT = 'commitment'
TYPE_COMMITMENT_RELEASE = 'commitment_release'
TYPE_OBLIGATION = 'obligation'
TYPE_OBLIGATION_SETTLE = 'obligation_settle'
# An analytic item carrying neither flag is ordinary expenditure against the
# budget position. budget.lines calls this figure practical_amount and the
# Commitment Register exposes it as Practical Amount, so the same word is used
# here rather than inventing a third one.
TYPE_PRACTICAL = 'practical'
TYPE_CARRY_FORWARD = 'carry_forward'

STAGE_PO = 'po'
STAGE_BILL = 'bill'
STAGE_PAYMENT = 'payment'

# Reading order of the ledger. Movements are ordered by where they sit in the
# cycle first and by date second, because document dates cannot be trusted to
# express causality: a future-dated bill settled today, or a PO encumbrance
# stamped with its creation date, both produce a date order in which an
# obligation is settled before it is raised. Ordering by cycle position keeps
# the running balance readable — commitment raised, commitment released,
# obligation raised, obligation settled — whatever the dates say.
TYPE_SEQUENCE = {
    TYPE_CARRY_FORWARD: -1,
    TYPE_COMMITMENT: 0,
    TYPE_COMMITMENT_RELEASE: 1,
    TYPE_OBLIGATION: 2,
    TYPE_OBLIGATION_SETTLE: 3,
    TYPE_PRACTICAL: 4,
}

# Display sign. The stored amounts do not share a convention between the two
# halves of the cycle — a commitment is raised positive and released negative,
# an obligation raised negative and settled positive — so a column of raw
# amounts cannot be added up by eye. Presented, every movement that puts
# something onto the position reads positive and everything that takes it off
# reads negative, which is what makes the running balance legible.
RAISING_TYPES = (TYPE_COMMITMENT, TYPE_OBLIGATION)
CLEARING_TYPES = (TYPE_COMMITMENT_RELEASE, TYPE_OBLIGATION_SETTLE)

TYPE_STAGE = {
    TYPE_COMMITMENT: STAGE_PO,
    TYPE_COMMITMENT_RELEASE: STAGE_BILL,
    TYPE_OBLIGATION: STAGE_BILL,
    TYPE_OBLIGATION_SETTLE: STAGE_PAYMENT,
}

# Only actual vendor bills are searchable. Vendor credit notes ('in_refund',
# the RBILL/* sequence) are not lifecycle entry points of their own: when one is
# reconciled against a bill it already surfaces on that bill's dashboard as a
# settlement movement, via the same matched_debit/credit query as payments.
BILL_TYPES = ('in_invoice', 'in_receipt')

# A commitment line sitting on one of these moves is the obligation the
# purchase document raised; on anything else (a payment entry, a cash-basis
# entry) it is that obligation being settled. This is how a combination-matched
# line is classified when there is no document link back to the searched bill.
OBLIGATION_MOVE_TYPES = ('in_invoice', 'in_receipt', 'in_refund')

# What raised a movement, as shown in the Source / Type column and on the
# Commitment Source node. Read off the document behind the line; a line with no
# document at all was written straight onto the position by another module —
# salary and allowance, disaster, other expenditure — and is SOURCE_DIRECT.
SOURCE_PO = 'purchase_order'
SOURCE_BILL = 'vendor_bill'
SOURCE_PAYMENT = 'payment'
SOURCE_ENTRY = 'journal_entry'
SOURCE_DIRECT = 'direct'

# Whether a movement is on the searched bill's own document trail, and through
# what. Anything else on the position is left unmatched.
MATCH_BILL = 'matched_bill'
MATCH_PAYMENT = 'matched_payment'
MATCH_PO = 'matched_po'

# Journal items that never carry a budget combination. tbip_accounting_method
# skips exactly these when it writes commitment lines (the payable counterpart,
# cash/bank movements, system accounts, and the layout-only rows), so reading a
# bill's combination has to skip them too — searching on the payable account
# would simply match nothing.
# Segment 1 is the Organization, and the only segment tbip_budget_control gives
# a tier to. Tier 1 — Central in tier.type — is the level a ministry sits at;
# its organisations and departments hang beneath it.
ORGANISATION_SEGMENT = 1
# Source of Fund is segment 2 in tbip_base; _fund_segment() falls back to the
# plan named "...Fund..." should the numbering differ.
SOURCE_OF_FUND_SEGMENT = 2

# Budget Control Level (res.company.control_level): which budget.lines field
# holds the budget code, and which account field gives it from an account -
# the same mapping as tbip_budget_check_dashboard.
BUDGET_CONTROL_LEVELS = {
    'group': ('account_chapter_id', 'chapter_group_id'),
    'sub_group': ('account_sub_chapter_id', 'account_chapter_id'),
    'account': ('account_id', False),
}
BUDGET_LEVEL_LABELS = {'group': 'Group', 'sub_group': 'Sub Group', 'account': 'Account'}
ORGANISATION_TIER1 = '1'

NON_BUDGET_ACCOUNT_TYPES = ('asset_cash', 'liability_payable')
NON_BUDGET_DISPLAY_TYPES = ('line_section', 'line_note', 'payment_term')

TRUTHY_PARAMS = ('1', 'True', 'true', 'TRUE', True)


class LifecycleDashboard(models.AbstractModel):
    _name = 'lifecycle.dashboard'
    _description = 'Lifecycle Dashboard Backend API'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _type_labels(self):
        return {
            TYPE_COMMITMENT: _('Commitment Raised'),
            TYPE_COMMITMENT_RELEASE: _('Commitment Utilized'),
            TYPE_OBLIGATION: _('Obligation Raised'),
            TYPE_OBLIGATION_SETTLE: _('Obligation Settled'),
            TYPE_PRACTICAL: _('Practical'),
            TYPE_CARRY_FORWARD: _('Carry-Forward Balance'),
        }

    @api.model
    def _analytic_columns(self):
        """(column name, root plan) for every analytic column that actually
        exists on account.analytic.line. Only root plans own a column; child
        plans share their root's, so the real plan is read off the account."""
        Line = self.env['account.analytic.line']
        columns = []
        for plan in self.env['account.analytic.plan'].sudo().search([('parent_id', '=', False)]):
            column = plan._strict_column_name()
            if column in Line._fields:
                columns.append(column)
        return columns

    @api.model
    def _analytic_labels(self, line, columns):
        """Every analytic account carried by ``line``, as 'Plan: Account'."""
        accounts = []
        for column in columns:
            account = line[column]
            if account:
                accounts.append({
                    'plan': account.plan_id.display_name or '',
                    'account': account.display_name or '',
                })
        return accounts

    @api.model
    def _item_vals(self, line, columns, stage, type_key, document, model, res_id):
        return {
            'id': line.id,
            'date': fields.Date.to_string(line.date) or '',
            'label': line.name or '',
            'document': document,
            'document_model': model,
            'document_id': res_id,
            'stage': stage,
            'type': type_key,
            'analytics': self._analytic_labels(line, columns),
            'amount': line.amount,
        }

    @api.model
    def _find_bill(self, bill_reference):
        """Exact reference wins; only fall back to a partial match when no bill
        matches exactly, so that searching 'BILL/2026/0045' never silently
        resolves to 'BILL/2026/00451'."""
        Move = self.env['account.move']
        # Draft and cancelled bills are not lifecycle entry points: a draft has
        # raised nothing yet, and a cancelled one has had its postings reversed.
        base = [('move_type', 'in', BILL_TYPES), ('state', '=', 'posted')]
        exact = Move.search(
            base + ['|', ('name', '=', bill_reference), ('ref', '=', bill_reference)]
        )
        if exact:
            return exact
        return Move.search(
            base + ['|', ('name', 'ilike', bill_reference), ('ref', 'ilike', bill_reference)],
            limit=10,
        )

    # ------------------------------------------------------------------
    # Accounting combination
    #
    # The document trail (PO line -> bill line -> reconciled payment) only ever
    # finds what this bill is wired to. A commitment can also reach the same
    # budget position from somewhere the bill has no link to at all — a salary
    # and allowance commitment, a direct obligation, an other-expenditure
    # entry, or a revision that re-raised the same commitment from a second
    # source. Those are found by the accounting combination the bill posts to:
    # fiscal year + account + segment 1..10.
    # ------------------------------------------------------------------

    @api.model
    def _segment_map(self):
        """``{segment number: {'plan': plan, 'column': column, 'name': name}}``
        for every analytic plan tagged as a segment in tbip_base.

        The bill carries its combination as account.move.segment1..segment10,
        while an analytic item carries the same values in the plan columns
        (account_id / x_plan<id>_id) — tbip_base turns the move segments into
        the line's analytic distribution, so the two are one combination under
        two names. Matching on the plan column keeps the search on indexed
        columns of account.analytic.line instead of joining out to account_move
        once per segment.
        """
        Line = self.env['account.analytic.line']
        Move = self.env['account.move']
        segments = {}
        plans = self.env['account.analytic.plan'].sudo().search([('segments', '!=', False)])
        for plan in plans:
            number = plan.segment_number
            column = plan._column_name()
            if not number or not column or column not in Line._fields:
                continue
            if 'segment%s' % number not in Move._fields:
                continue
            segments[number] = {
                'plan': plan,
                'column': column,
                'name': plan.display_name or _('Segment %s') % number,
            }
        return dict(sorted(segments.items()))

    @api.model
    def _bill_fiscal_year(self, move):
        """The fiscal year the bill posts into — the same window budget.lines
        and the commitment/obligation ledger work in."""
        date = move.invoice_date or move.date
        if not date:
            return self.env['account.fiscal.year']
        return self.env['account.fiscal.year'].search([
            ('date_from', '<=', date),
            ('date_to', '>=', date),
            ('company_id', '=', move.company_id.id),
        ], limit=1)

    @api.model
    def _bill_period(self, move, fiscal_year):
        date = move.invoice_date or move.date
        Period = self.env['account.fiscal.period']
        if not fiscal_year or not date:
            return Period
        domain = [
            ('fiscalyear_id', '=', fiscal_year.id),
            ('date_from', '<=', date),
            ('date_to', '>=', date),
        ]
        # Opening/closing periods share their dates with a regular period; the
        # regular one is the period the bill actually belongs to.
        return Period.search(domain + [('special', '=', False)], limit=1) \
            or Period.search(domain, limit=1)

    @api.model
    def _bill_segments(self, move, segment_map):
        """The bill's segment combination as ``{number: account}``. Segments are
        header fields on account.move, so every line of the bill shares them."""
        return {
            number: move['segment%s' % number]
            for number in segment_map
        }

    @api.model
    def _bill_accounts(self, move):
        """The budget accounts this bill posts to, with the bill amount behind
        each one.

        Read from two sides, because neither alone is complete.

        The journal items give the accounts and the amounts, tax lines
        included: tbip_accounting_method raises an obligation for every
        analytic distribution line it prepares, tax among them, and a tax line
        posts to its own account, so dropping it would lose a real obligation.
        Dropped here is only what carries no budget position — the payable
        counterpart, cash movements, system accounts and the section/note rows.

        The bill's own analytic items then add whatever that scan cannot see.
        They carry general_account_id exactly as the posting module resolved
        it, so an account the journal scan skipped — one flagged system
        defined, or swapped out by a cash-basis posting — still enters the
        combination if the bill provably raised a commitment or an obligation
        on it. Without this a bill whose expense account is system defined
        reports no combination at all, even while its obligation is sitting
        right there on the ledger.
        """
        accounts = {}

        def _add(account, amount=0.0, lines=0):
            if not account or account.account_type in NON_BUDGET_ACCOUNT_TYPES:
                return
            entry = accounts.setdefault(
                account.id, {'account': account, 'amount': 0.0, 'lines': 0}
            )
            entry['amount'] += amount
            entry['lines'] += lines

        for line in move.line_ids:
            if line.display_type in NON_BUDGET_DISPLAY_TYPES:
                continue
            # Cash-basis and modified-cash postings swap account_id for an
            # interim account and keep the budget account in real_account_id;
            # the analytic items are written against the latter.
            account = line.real_account_id or line.account_id
            if not account or account.system_defined:
                continue
            _add(account, line.balance, 1)

        for line in self.env['account.analytic.line'].search([
            ('move_line_id.move_id', '=', move.id),
            '|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
        ]):
            _add(line.general_account_id)

        return accounts

    @api.model
    def _account_scope(self, accounts):
        """How wide "the same account" is, per the company's budget control
        level.

        budget.lines attaches analytic items to a budget position by group, sub
        group or account depending on ``control_level``; the dashboard has to
        use the same rule or it would report a different figure than the budget
        for the very same combination. It also matters for the trail: with
        group-level control a PO can be encumbered on one account and the bill
        posted to another inside the same group, and only the widened scope
        finds both.

        Returns ``(level, domain, label)``.
        """
        enabled = self.env['ir.config_parameter'].sudo().get_param(
            'tbip_base.enable_budget_control'
        ) in TRUTHY_PARAMS
        level = self.env.company.control_level

        if enabled and level == 'group':
            groups = accounts.mapped('chapter_group_id')
            if groups:
                return 'group', [('account_chapter_id', 'in', groups.ids)], _('Group')
        elif enabled and level == 'sub_group':
            sub_groups = accounts.mapped('account_chapter_id')
            if sub_groups:
                return 'sub_group', [('account_sub_chapter_id', 'in', sub_groups.ids)], _('Sub Group')

        return 'account', [('general_account_id', 'in', accounts.ids)], _('Account')

    @api.model
    def _classify(self, line):
        """Commitment / obligation type of an analytic item: the flag says which
        half of the cycle it belongs to, the document that wrote it says whether
        it raises or clears.

        That is the lifecycle itself — the purchase order raises the commitment,
        the bill releases it and raises the obligation in its place, the payment
        settles the obligation — so the document a line hangs off is what its
        type means. Nothing is inferred from the amount: the sign convention is
        not uniform across the writers (a PO encumbrance and the bill
        encumbrance that reverses it are not reliably opposite), so reading it
        would relabel a raised commitment as a released one.
        """
        if line.is_encumbrance:
            # Only a bill posts an encumbrance against a journal item; the
            # purchase order's own encumbrance has none.
            return TYPE_COMMITMENT_RELEASE if line.move_line_id else TYPE_COMMITMENT
        if not line.is_commitment:
            # Neither flag: ordinary expenditure posted against the position.
            return TYPE_PRACTICAL
        if not line.move_line_id:
            # A commitment written straight onto the combination with no journal
            # item behind it — a salary and allowance or other expenditure entry
            # — raises an obligation; there is nothing earlier for it to settle.
            return TYPE_OBLIGATION
        move_type = line.move_line_id.move_id.move_type
        return TYPE_OBLIGATION if move_type in OBLIGATION_MOVE_TYPES else TYPE_OBLIGATION_SETTLE

    @api.model
    def _line_stage(self, line):
        """Where in the cycle an analytic item was posted. Taken from the
        document behind it, not from its type: a release posted when a purchase
        order is cancelled belongs to the PO stage, not the bill stage."""
        if line.purchase_line_id and not line.move_line_id:
            return STAGE_PO
        move_type = line.move_line_id.move_id.move_type
        if move_type in OBLIGATION_MOVE_TYPES:
            return STAGE_BILL
        return STAGE_PAYMENT if move_type else STAGE_BILL

    @api.model
    def _signed_amount(self, line, type_key):
        """The amount as the ledger should read it: positive puts something onto
        the budget position, negative takes it off. See RAISING_TYPES."""
        if type_key in RAISING_TYPES:
            return abs(line.amount)
        if type_key in CLEARING_TYPES:
            return -abs(line.amount)
        return line.amount

    @api.model
    def _source_labels(self):
        return {
            SOURCE_PO: _('Purchase Order'),
            SOURCE_BILL: _('Vendor Bill'),
            SOURCE_PAYMENT: _('Payment'),
            SOURCE_ENTRY: _('Journal Entry'),
            SOURCE_DIRECT: _('Direct Entry'),
        }

    @api.model
    def _direct_source_label(self, line):
        """Name the module that wrote a movement carrying no document —
        'Salary & Allowance Commitment', 'Disaster Commitment'.

        Nothing on account.analytic.line records this, so it is read back in
        order of how trustworthy the source is:

          1. the Bill Type on the line, when that field is present and set —
             the only structured answer available;
          2. the description, which these modules write as
             '[SAC/T1/00001] Salary & Allowance Commitment - December 2027';
             the name is what sits between the reference and the period;
          3. the reference prefix, e.g. 'SAC';
          4. a generic label.

        Override this method — or set Bill Type on the lines — to pin the name
        instead of relying on how the description happens to be worded.
        """
        bill_type = 'bill_type_id' in line._fields and line.bill_type_id
        if bill_type:
            return bill_type.display_name

        name = line.name or ''
        if ']' in name:
            name = name.split(']', 1)[1]
        # Strip a trailing period qualifier: '… - December 2027'.
        name = name.rsplit(' - ', 1)[0].strip() if ' - ' in name else name.strip()
        if name:
            return name

        reference = line.ref or line.name or ''
        if '/' in reference:
            return reference.split('/', 1)[0]
        return reference or self._source_labels()[SOURCE_DIRECT]

    @api.model
    def _has_bill_type(self):
        """Whether account.analytic.line carries Bill Type on this deployment.

        It is the classification the business actually uses — salary, other
        expenditure, contract, purchase order — so where it exists it is what
        Source / Type shows. Not every build has the field, hence the guard.
        """
        return 'bill_type_id' in self.env['account.analytic.line']._fields

    @api.model
    def _line_bill_type(self, line):
        if not self._has_bill_type():
            return {'id': False, 'label': ''}
        bill_type = line.bill_type_id
        return {
            'id': bill_type.id or False,
            'label': bill_type.display_name or '' if bill_type else '',
        }

    @api.model
    def _source_of(self, line):
        """What raised this movement.

        Two answers, and the payload carries both. ``bill_type`` is the
        business classification stamped on the line — salary, other
        expenditure, contract, purchase order — and is what the Source / Type
        column shows whenever it is set. ``key`` and ``label`` are read off the
        document behind the line, and stand in when Bill Type is empty; they
        also drive the Document link, which Bill Type cannot.
        """
        labels = self._source_labels()

        bill_type = self._line_bill_type(line)

        def _result(key, label, reference, model, res_id):
            return {
                'key': key,
                'label': label,
                # What the Source / Type column prints: the business
                # classification when it is there, the document otherwise.
                'display': bill_type['label'] or label,
                'bill_type_id': bill_type['id'],
                'bill_type': bill_type['label'],
                'reference': reference or '',
                'model': model,
                'id': res_id,
            }

        if line.purchase_line_id and not line.move_line_id:
            order = line.purchase_line_id.order_id
            return _result(SOURCE_PO, labels[SOURCE_PO], order.name,
                           'purchase.order', order.id)

        move = line.move_line_id.move_id
        if not move:
            return _result(SOURCE_DIRECT, self._direct_source_label(line),
                           line.ref or line.name, False, False)

        # 18.0 renamed account.move.payment_id -> origin_payment_id.
        payment = move.origin_payment_id
        if payment:
            key, reference, model, res_id = (
                SOURCE_PAYMENT, payment.name or move.name, 'account.payment', payment.id
            )
        elif move.move_type in OBLIGATION_MOVE_TYPES:
            key, reference, model, res_id = (
                SOURCE_BILL, move.name, 'account.move', move.id
            )
        else:
            key, reference, model, res_id = (
                SOURCE_ENTRY, move.name, 'account.move', move.id
            )
        return _result(key, labels[key], reference, model, res_id)

    @api.model
    def _related_document(self, line):
        """The journal document a movement was posted on, for the Related To
        column. Empty for a purchase order encumbrance and for anything written
        straight onto the position — neither has a journal document."""
        move = line.move_line_id.move_id
        if not move:
            return {'name': '', 'model': False, 'id': False}
        payment = move.origin_payment_id
        if payment:
            return {'name': payment.name or move.name or '',
                    'model': 'account.payment', 'id': payment.id}
        return {'name': move.name or '', 'model': 'account.move', 'id': move.id}

    @api.model
    def _match_of(self, line, move, direct_ids):
        """How a movement attaches to the searched bill, if at all. Only the
        bill's own trail is matched — everything else shares the budget position
        and nothing more. The position view has no bill, so nothing matches."""
        if not move or line.id not in direct_ids:
            return {'key': False, 'label': ''}
        if line.purchase_line_id and not line.move_line_id:
            return {'key': MATCH_PO, 'label': _('Matched PO')}
        if line.move_line_id.move_id == move:
            return {'key': MATCH_BILL, 'label': _('Matched Bill')}
        return {'key': MATCH_PAYMENT, 'label': _('Matched Payment')}

    @api.model
    def _commitment_source(self, items):
        """The Commitment Source node: what raised the commitment on this
        position. One source is the ordinary case; a position fed from more than
        one says so rather than picking a winner."""
        seen = {}
        for item in items:
            if item['type'] != TYPE_COMMITMENT:
                continue
            source = item['source']
            entry = seen.setdefault(
                source.get('display') or source['label'],
                dict(source, count=0, amount=0.0),
            )
            entry['count'] += 1
            entry['amount'] += item['amount']

        if not seen:
            return False
        if len(seen) == 1:
            return list(seen.values())[0]
        total = sum(e['count'] for e in seen.values())
        return {
            'key': False,
            'label': _('%s sources') % len(seen),
            'reference': '',
            'model': False,
            'id': False,
            'count': total,
            'amount': sum(e['amount'] for e in seen.values()),
        }

    @api.model
    def _combination_domain(self, company, fiscal_year, segments, segment_map,
                            account_domain, fiscal_year_only=False):
        """Analytic items on one accounting combination.

        Only the four lifecycle movements are listed — commitment raised and
        settled, obligation raised and settled — so the flags are what qualifies
        an item. Ordinary expenditure lines carry neither flag and are left out.

        Cash-basis entries are excluded too. Under a cash-basis or
        modified-cash company every posting is mirrored by a CABA entry that
        re-states the same amount against the same combination, so leaving them
        in would count the position twice.

        Unbounded in time by default: a commitment can be raised in any year and
        still be the one this bill consumes, so every movement on the position is
        listed. ``fiscal_year_only`` clamps it to the fiscal year the bill posts
        into, which is the window budget.lines and the budget reports work in.
        """
        domain = [
            '|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
            ('company_id', '=', company.id),
            # Exclude cancelled Purchase Orders
            '|', ('purchase_line_id', '=', False),
            ('purchase_line_id.order_id.state', '!=', 'cancel'),
            # Only postings that stand. This search reaches documents the bill
            # has no link to, so it is the one that can pick up an analytic item
            # left behind by a draft or cancelled move. A purchase order's
            # encumbrance has no journal item at all and is kept.
            '|', ('move_line_id', '=', False),
            ('move_line_id.move_id.state', '=', 'posted'),
            # Drop the cash-basis mirrors, except the ones a payment produced.
            #
            # A cash-basis entry raised alongside the bill only re-states the
            # bill's own posting and would count the position twice. One raised
            # when a payment is reconciled is different: it is where the
            # settlement is recognised against the real account, and therefore
            # the only place the settlement lands inside this combination at
            # all — the payment's own commitment line sits on the outstanding
            # payments account, outside it. Excluding those would leave every
            # obligation on the position reading as unsettled.
            #
            # "A payment produced it" is read off the reconciliation the entry
            # was generated from: one side of it belongs to a payment move.
            #
            # The leading OR on the journal item is load-bearing — written as a
            # bare '=' False on the path, a PO encumbrance, which has no
            # journal item at all, would be swept out with the mirrors.
            '|', ('move_line_id', '=', False),
            '|',
            '&', ('move_line_id.move_id.tax_cash_basis_origin_move_id', '=', False),
            ('move_line_id.move_id.tax_cash_basis_rec_id', '=', False),
            '|', ('move_line_id.move_id.tax_cash_basis_rec_id.debit_move_id'
                  '.move_id.origin_payment_id', '!=', False),
            ('move_line_id.move_id.tax_cash_basis_rec_id.credit_move_id'
             '.move_id.origin_payment_id', '!=', False),
        ]
        domain += account_domain

        if fiscal_year_only and fiscal_year:
            domain += [('date', '>=', fiscal_year.date_from), ('date', '<=', fiscal_year.date_to)]

        for number, account in segments.items():
            domain.append((segment_map[number]['column'], '=', account.id if account else False))
        return domain

    @api.model
    def _combination_item_vals(self, line, columns, direct_ids, move=False):
        source = self._source_of(line)
        match = self._match_of(line, move, direct_ids)
        vals = self._item_vals(
            line, columns, self._line_stage(line), self._classify(line),
            source['reference'], source['model'], source['id'],
        )
        vals.update({
            # What raised it, for the Source / Type column and the Commitment
            # Source node.
            'source': source,
            # The journal document it was posted on, for Related To. A purchase
            # order encumbrance and a directly written commitment have none.
            'related_to': self._related_document(line),
            # How it attaches to the searched bill, for the Match badge.
            'match_key': match['key'],
            'match_label': match['label'],
            # The amount as the ledger reads it: onto the position positive,
            # off it negative. `amount` keeps the value as stored.
            'signed_amount': self._signed_amount(line, self._classify(line)),
            # 'direct' if this movement is on the searched bill's own document
            # trail, 'combination' if it only shares the budget position.
            'match': 'direct' if (move and line.id in direct_ids) else 'combination',
            'account': {
                'id': line.general_account_id.id,
                'code': line.general_account_id.code or '',
                'name': line.general_account_id.display_name or '',
            },
            'reference': line.ref or '',
        })
        return vals

    @api.model
    def _pct(self, part, whole):
        return min(abs(part) / abs(whole) * 100.0, 100.0) if whole else 0.0

    @api.model
    def _status(self, settled_pct):
        if settled_pct >= 99.99:
            return 'settled', _('Fully Settled')
        if settled_pct > 0:
            return 'partial', _('Partially Settled')
        return 'open', _('Open')

    @api.model
    def _fetch_combination(self, move, columns, direct_ids, fiscal_year_only=False):
        """Everything committed or obligated against this bill's accounting
        combination, whatever raised it."""
        warnings = []
        segment_map = self._segment_map()
        if not segment_map:
            warnings.append(_(
                "No analytic plan is tagged as a Segment, so the accounting "
                "combination cannot be read."
            ))

        fiscal_year = self._bill_fiscal_year(move)
        if fiscal_year_only and not fiscal_year:
            warnings.append(_(
                "No fiscal year covers %(date)s, so every movement on the "
                "combination is listed regardless of year.",
                date=fields.Date.to_string(move.invoice_date or move.date) or _('the bill date'),
            ))
        period = self._bill_period(move, fiscal_year)

        segments = self._bill_segments(move, segment_map)
        accounts_by_id = self._bill_accounts(move)
        accounts = self.env['account.account'].browse(list(accounts_by_id))

        combination = {
            'fiscal_year': {
                'id': fiscal_year.id,
                'name': fiscal_year.name,
                'date_from': fields.Date.to_string(fiscal_year.date_from) or '',
                'date_to': fields.Date.to_string(fiscal_year.date_to) or '',
            } if fiscal_year else False,
            'period': {
                'id': period.id,
                'name': period.code or period.display_name or '',
                'date_from': fields.Date.to_string(period.date_from) or '',
                'date_to': fields.Date.to_string(period.date_to) or '',
            } if period else False,
            'fiscal_year_only': bool(fiscal_year_only and fiscal_year),
            'segments': [{
                'number': number,
                'plan': segment_map[number]['name'],
                'id': account.id if account else False,
                'name': account.display_name if account else '',
            } for number, account in segments.items()],
            'accounts': [{
                'id': entry['account'].id,
                'code': entry['account'].code or '',
                'name': entry['account'].display_name or '',
                'bill_amount': entry['amount'],
            } for entry in accounts_by_id.values()],
            'items': [],
            'sources': [],
            'commitment_source': False,
            'amounts': {},
            'warnings': warnings,
        }

        if not accounts:
            warnings.append(_(
                "This bill posts to no budget account, so it has no accounting "
                "combination to trace."
            ))
            _logger.info(
                "Lifecycle dashboard: bill %s (id=%s) carries no budget account.",
                move.name, move.id,
            )
            combination['amounts'] = self._combination_amounts([])
            combination['control_level'] = 'account'
            combination['control_level_label'] = _('Account')
            return combination

        level, account_domain, level_label = self._account_scope(accounts)
        combination['control_level'] = level
        combination['control_level_label'] = level_label

        domain = self._combination_domain(
            move.company_id, fiscal_year, segments, segment_map, account_domain,
            fiscal_year_only=fiscal_year_only,
        )
        # One search for the whole combination — the segments are bill header
        # fields, so every account on the bill shares them and they go into a
        # single indexed query instead of one query per bill line.
        lines = self.env['account.analytic.line'].search(domain, order='date asc, id asc')

        # PREFETCH OPTIMIZATION:
        # Load related records into cache to prevent N+1 queries during the loop
        lines.mapped('move_line_id.move_id.origin_payment_id')
        lines.mapped('purchase_line_id.order_id')
        lines.mapped('general_account_id')

        items = [
            self._combination_item_vals(line, columns, direct_ids, move)
            for line in lines
        ]
        
        items.sort(key=lambda item: (TYPE_SEQUENCE[item['type']], item['date'], item['id']))

        running = 0.0
        for item in items:
            running += item['signed_amount']
            item['running_balance'] = running

        combination['items'] = items
        combination['sources'] = self._combination_sources(items)
        combination['commitment_source'] = self._commitment_source(items)
        combination['amounts'] = self._combination_amounts(items)

        matched_ids = set(lines.ids)
        missed = direct_ids - matched_ids
        if missed:
            # Not an error, and not shown on screen: a settlement posts to the
            # outstanding payments account and a PO can be encumbered against a
            # distribution that differs from the bill's segments, so a trail
            # movement sitting outside the position is ordinary. Logged only,
            # for when a figure has to be traced.
            _logger.info(
                "Lifecycle dashboard: bill %s (id=%s) has %s linked analytic "
                "item(s) outside its own combination: %s",
                move.name, move.id, len(missed), sorted(missed),
            )
        if not items:
            _logger.info(
                "Lifecycle dashboard: no commitment/obligation item matches the "
                "combination of bill %s (id=%s) — accounts %s, segments %s.",
                move.name, move.id, accounts.ids,
                {n: (a.id if a else False) for n, a in segments.items()},
            )

        return combination

    @api.model
    def _combination_sources(self, items):
        """Distinct documents behind the matched items. A combination routinely
        carries several — a PO commitment, a salary and allowance commitment and
        a direct obligation can all sit on the same budget position, and a
        revision raises a second commitment from a second source."""
        sources = {}
        for item in items:
            key = (item['document_model'], item['document_id'], item['document'])
            source = sources.setdefault(key, {
                'name': item['document'],
                'model': item['document_model'],
                'id': item['document_id'],
                'match': item['match'],
                'count': 0,
                'amount': 0.0,
                'types': [],
            })
            source['count'] += 1
            source['amount'] += item['amount']
            if item['type'] not in source['types']:
                source['types'].append(item['type'])
            if item['match'] == 'direct':
                source['match'] = 'direct'
        return sorted(sources.values(), key=lambda s: (s['match'] != 'direct', s['name']))

    @api.model
    def _combination_amounts(self, items):
        """Signed totals per movement type, plus what is left to clear.

        Every total is the sum of distinct analytic items, so a raise and the
        line that clears it net off instead of being counted twice.

        What is left open is computed on magnitudes rather than by adding the
        signed totals, because the two halves of the cycle do not share a sign
        convention: a commitment is raised positive and released negative, an
        obligation raised negative and settled positive. Adding the signed pairs
        happens to work per ledger but never across them, which is why there is
        no single net figure here — a commitment balance and an obligation
        balance are not the same quantity and summing them means nothing.

        Positive open always reads the same way: still to clear. Negative means
        cleared for more than was raised.

        The balance is those two added — what the budget still has tied up in
        this position, whether as an encumbrance nobody has billed yet or as an
        obligation nobody has paid yet:

            PO      +100,000  commitment raised
            bill     -50,000  commitment released     -> 50,000 still encumbered
            bill     -50,000  obligation raised
            payment  +50,000  obligation settled      ->      0 still owed
                                                   balance 50,000

        Adding the raw amounts would reach 50,000 here too, but only because
        the obligation happens to net to zero. Settle it partially and the raw
        sum falls as the obligation grows, which is backwards; adding the open
        figures holds in every case.
        """
        totals = dict.fromkeys(TYPE_SEQUENCE, 0.0)
        counts = dict.fromkeys(TYPE_SEQUENCE, 0)
        for item in items:
            totals[item['type']] += item['amount']
            counts[item['type']] += 1
        return self._amounts_from_totals(totals, counts)

    @api.model
    def _amounts_from_totals(self, totals, counts):
        """The figures behind the three summary cards, from per-type totals.

        Split out from _combination_amounts so a view that aggregates thousands
        of lines can total them as it scans, without building a dict per
        movement only to add it up.
        """
        commitment = totals[TYPE_COMMITMENT]
        commitment_released = totals[TYPE_COMMITMENT_RELEASE]
        obligation = totals[TYPE_OBLIGATION]
        obligation_settled = totals[TYPE_OBLIGATION_SETTLE]
        settled_pct = self._pct(obligation_settled, obligation)
        status_key, status_label = self._status(settled_pct)

        commitment_open = abs(commitment) - abs(commitment_released)
        obligation_open = abs(obligation) - abs(obligation_settled)

        return {
            'commitment': commitment,
            'commitment_released': commitment_released,
            'commitment_open': commitment_open,
            'commitment_released_pct': round(self._pct(commitment_released, commitment)),
            'obligation': obligation,
            'obligation_settled': obligation_settled,
            'obligation_open': obligation_open,
            'obligation_settled_pct': round(settled_pct),
            'over_settled': obligation_open < 0,
            # Open amounts of the selected period only: nothing is brought
            # forward from earlier years.
            'balance': commitment_open + obligation_open,
            'total_movements': sum(counts.values()),
            # Ordinary expenditure on the position. Reported on its own and kept
            # out of the balance: it is what was actually spent, not something
            # left to clear, and the obligation it belongs to is already counted.
            'practical': totals[TYPE_PRACTICAL],
            'counts': counts,
            'status': status_key,
            'status_label': status_label,
        }

    # ------------------------------------------------------------------
    # Public API — segment combination view
    #
    # The bill view answers "what happened to this bill". This one answers the
    # question the other way round: choose an organisational scope and a budget
    # combination, and read every commitment and obligation standing against it.
    # ------------------------------------------------------------------

    # How many movements the Recent Movements list shows before the client has
    # to ask for the rest.
    RECENT_MOVEMENTS = 10
    # How many movements the "Changes since snapshot" card lists.
    SNAPSHOT_CHANGES = 200
    # Organisations per page of the summary table.
    ORGANISATION_PAGE = 10

    @api.model
    def _organisation_spec(self):
        """The segment map entry for Organization, or False if segment 1 is not
        configured as an analytic plan on this deployment."""
        return self._segment_map().get(ORGANISATION_SEGMENT, False)

    @api.model
    def _tier1_organisations(self):
        """Organisations sitting at Tier 1 — the ministries. tier.type is only
        meaningful for segment 1, which is why nothing else is tiered."""
        spec = self._organisation_spec()
        Account = self.env['account.analytic.account']
        if not spec or 'tier_type_id' not in Account._fields:
            return Account
        return Account.search([
            ('plan_id', '=', spec['plan'].id),
            ('tier_type_id.tier', '=', ORGANISATION_TIER1),
            ('block_entries', '=', False),
            ('parent_id', '=', False),
        ], order='complete_name')

    @api.model
    def _scope_organisations(self, tier1, organisation=False, direct_only=False):
        """The organisations in scope, and how the scope breaks down.

        Choosing a Tier 1 takes everything beneath it, because postings sit on
        the department rather than the ministry. Choosing one organisation
        underneath narrows to that branch.
        """
        Account = self.env['account.analytic.account']
        root = organisation or tier1
        if not root:
            spec = self._organisation_spec()
            if spec:
                branch = Account.search([('plan_id', '=', spec['plan'].id), ('block_entries', '=', False)])
                orgs = branch.filtered(lambda a: a.tier_type_id.tier == ORGANISATION_TIER1 and not a.parent_id)
                return Account, {
                    'organisations': len(orgs),
                    'departments': len(branch) - len(orgs)
                }
            return Account, {'organisations': 0, 'departments': 0}
        
        if direct_only:
            return root, {'organisations': 1, 'departments': 0}
            
        branch = Account.search([('id', 'child_of', root.id)])
        direct = branch.filtered(lambda a: a.parent_id == root)
        return branch, {
            # Direct children are the organisations; anything deeper is a
            # department of one of them.
            'organisations': len(direct),
            'departments': max(len(branch) - len(direct) - 1, 0),
        }

    def _organisation_row(self, org, name, totals, children=None):
        figures = self._amounts_from_totals(totals, dict.fromkeys(TYPE_SEQUENCE, 0))
        children = children or []
        return {
            'id': org.id if org else False,
            'name': name,
            'code': (org.code or '') if org else '',
            'short_name': (org.name or name) if org else name,
            'committed': figures['commitment'],
            'obligated': figures['obligation'],
            'settled': figures['obligation_settled'],
            'commitment_open': figures['commitment_open'],
            'obligation_open': figures['obligation_open'],
            'balance': figures['balance'],
            'status': figures['status'],
            'status_label': figures['status_label'],
            'children': children,
            # Lets the pop-up search find a parent by its children's names.
            'children_names': ' '.join(c['name'] for c in children),
        }

    def _organisation_tree(self, per_org, root):
        """Organisation rows rolled up to the level just under ``root``
        (the Tier 1 ministries when there is no root). Each top row carries
        its own movements plus its descendants', and lists as ``children``
        every organisation of its branch that has movements."""
        Account = self.env['account.analytic.account']
        tops = {}
        for bucket in per_org.values():
            org = Account.browse(bucket['id']) if bucket['id'] else Account
            top = org
            if org:
                while top.parent_id and top != root and top.parent_id != root:
                    top = top.parent_id
            entry = tops.get(top.id or False)
            if not entry:
                entry = tops[top.id or False] = {
                    'org': top,
                    'name': top.display_name if top else bucket['name'],
                    'totals': dict.fromkeys(TYPE_SEQUENCE, 0.0),
                    'members': [],
                }
            for key, amount in bucket['totals'].items():
                entry['totals'][key] += amount
            entry['members'].append((org, bucket))
        rows = []
        for entry in tops.values():
            members = entry['members']
            # A branch with movements only on the top organisation itself
            # has nothing to expand.
            children = []
            if not (len(members) == 1 and members[0][0] == entry['org']):
                for org, bucket in members:
                    name = bucket['name']
                    if org and org == entry['org']:
                        name = _('%s (direct postings)', name)
                    children.append(self._organisation_row(org, name, bucket['totals']))
                children.sort(key=lambda row: row['name'])
            rows.append(self._organisation_row(
                entry['org'], entry['name'], entry['totals'], children))
        rows.sort(key=lambda row: row['name'])
        return rows

    @api.model
    def get_position_filters(self):
        """Everything the scope and combination controls need, in one call."""
        # Commitment/obligation lines can sit on parent (view) accounts;
        # tbip_account_parent hides those without this context and reading
        # them raises an AccessError.
        self = self.with_context(show_parent_account=True)
        company = self.env.company
        segment_map = self._segment_map()
        user = self.env.user

        fiscal_years = self.env['account.fiscal.year'].search(
            [('company_id', '=', company.id)], order='date_from desc',
        )
        today = fields.Date.context_today(self)
        current = fiscal_years.filtered(
            lambda fy: fy.date_from and fy.date_to and fy.date_from <= today <= fy.date_to
        )

        tier1 = self._tier1_organisations()
        
        allowed_seg1 = getattr(user, 'allowed_segment1_ids', False)
        if allowed_seg1 and allowed_seg1.ids:
            tier1 = tier1.filtered(lambda t: t.id in allowed_seg1.ids)

        tier1_list = []
        for org in tier1:
            child_domain = [('id', 'child_of', org.id), ('id', '!=', org.id)]
            if allowed_seg1 and allowed_seg1.ids:
                child_domain.append(('id', 'in', allowed_seg1.ids))
                
            children = self.env['account.analytic.account'].search(
                child_domain, order='complete_name'
            )
            
            tier1_list.append({
                'id': org.id,
                'name': org.display_name or '',
                'children': [{
                    'id': child.id, 'name': child.display_name or '',
                } for child in children],
            })

        # Every segment except Organization, which the scope controls own.
        segments = []
        for number, spec in segment_map.items():
            if number == ORGANISATION_SEGMENT:
                continue
                
            domain = [
                ('plan_id', '=', spec['plan'].id),
                ('block_entries', '=', False),
            ]
            
            allowed_field = f'allowed_segment{number}_ids'
            if hasattr(user, allowed_field):
                allowed_ids = getattr(user, allowed_field).ids
                if allowed_ids:
                    domain.append(('id', 'in', allowed_ids))
                    
            accounts = self.env['account.analytic.account'].search(domain, order='complete_name')
            segments.append({
                'number': number,
                'plan': spec['name'],
                'accounts': [{'id': a.id, 'name': a.display_name or ''} for a in accounts],
            })

        used = self.env['account.analytic.line'].read_group(
            ['|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
             ('company_id', '=', company.id),
             ('general_account_id', '!=', False)],
            ['general_account_id'], ['general_account_id'],
        )
        accounts = self.env['account.account'].browse(
            [g['general_account_id'][0] for g in used]
        ).exists()

        return {
            'fiscal_years': [{
                'id': fy.id, 'name': fy.name or '',
            } for fy in fiscal_years],
            'default_fiscal_year_id': (current[:1].id or fiscal_years[:1].id) or False,
            'tier1': tier1_list,
            'default_tier1_id': tier1[:1].id or False,
            'segments': segments,
            'accounts': sorted(
                [{'id': a.id, 'code': a.code or '', 'name': a.display_name or ''}
                 for a in accounts],
                key=lambda a: a['code'] or a['name'],
            ),
            'company': company.display_name or '',
        }

    @api.model
    def _position_domain(self, company, fiscal_year, org_ids, segments, segment_map,
                         account_ids):
        """Every lifecycle movement inside the chosen scope and combination."""
        domain = [
            '|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
            ('company_id', '=', company.id),
            ('date', '>=', fiscal_year.date_from),
            ('date', '<=', fiscal_year.date_to),
            
            # Exclude cancelled Purchase Orders
            '|', ('purchase_line_id', '=', False),
            ('purchase_line_id.order_id.state', '!=', 'cancel'),
            
            # The same two exclusions the bill view applies: unposted documents,
            # and cash-basis mirrors other than the ones a payment produced.
            '|', ('move_line_id', '=', False),
            ('move_line_id.move_id.state', '=', 'posted'),
            '|', ('move_line_id', '=', False),
            '|',
            '&', ('move_line_id.move_id.tax_cash_basis_origin_move_id', '=', False),
            ('move_line_id.move_id.tax_cash_basis_rec_id', '=', False),
            '|', ('move_line_id.move_id.tax_cash_basis_rec_id.debit_move_id'
                  '.move_id.origin_payment_id', '!=', False),
            ('move_line_id.move_id.tax_cash_basis_rec_id.credit_move_id'
             '.move_id.origin_payment_id', '!=', False),
        ]

        user = self.env.user
        spec = self._organisation_spec()
        if spec:
            allowed_seg1 = getattr(user, 'allowed_segment1_ids', False)
            allowed_ids = allowed_seg1.ids if allowed_seg1 else []

            if org_ids:
                if allowed_ids:
                    valid_org_ids = list(set(org_ids) & set(allowed_ids))
                    domain.append((spec['column'], 'in', valid_org_ids))
                else:
                    domain.append((spec['column'], 'in', list(org_ids)))
            elif allowed_ids:
                domain.append((spec['column'], 'in', allowed_ids))

        for number, value in (segments or {}).items():
            number = int(number)
            if number == ORGANISATION_SEGMENT or number not in segment_map:
                continue
            column = segment_map[number]['column']
            
            allowed_field = f'allowed_segment{number}_ids'
            allowed_ids = []
            if hasattr(user, allowed_field):
                allowed_seg = getattr(user, allowed_field)
                if allowed_seg:
                    allowed_ids = allowed_seg.ids
            
            if not value:
                if allowed_ids:
                    domain.extend(['|', (column, '=', False), (column, 'in', allowed_ids)])
                else:
                    domain.extend(['|', (column, '=', False), (f'{column}.block_entries', '=', False)])
            else:
                if value == 'none':
                    domain.append((column, '=', False))
                else:
                    val_id = int(value)
                    if allowed_ids and val_id not in allowed_ids:
                        domain.append((column, 'in', []))
                    else:
                        domain.append((column, '=', val_id))

        if account_ids:
            domain.append(('general_account_id', 'in', list(account_ids)))
        return domain

    # ------------------------------------------------------------------
    # Source of Fund grouping
    # ------------------------------------------------------------------

    def _with_group_fields(self, items, lines, segment_map):
        """Add the organisation and Source of Fund names to movement rows,
        for the Group by of the movement pop-ups. ``items`` and ``lines`` are
        in the same order."""
        spec = self._organisation_spec()
        org_column = spec['column'] if spec else False
        _number, fund_column = self._fund_segment(segment_map)
        for item, line in zip(items, lines):
            org = line[org_column] if org_column else False
            fund = line[fund_column] if fund_column else False
            item['organisation'] = org.display_name if org else ''
            item['fund'] = fund.display_name if fund else ''
            item['fund_id'] = fund.id if fund else False
        return items

    def _fund_segment(self, segment_map):
        """(number, column) of the Source of Fund segment, or (False, False)."""
        for number, spec in segment_map.items():
            if 'fund' in (spec['name'] or '').lower():
                return number, spec['column']
        spec = segment_map.get(SOURCE_OF_FUND_SEGMENT)
        return (SOURCE_OF_FUND_SEGMENT, spec['column']) if spec else (False, False)

    # ------------------------------------------------------------------
    # Budget balance of the chosen combination
    # ------------------------------------------------------------------

    def _budget_balance(self, fiscal_year, org_ids, segments, account_ids):
        """Distributed, allocated and consumed budget of the chosen combination:
        the approved budget lines of the fiscal year whose segments 2-10 are
        exactly as chosen - a segment left on "All" must be blank on the budget
        line, as in the Budget Availability Check - for the chosen organisation
        (or, with none chosen, every organisation of the scope), and the
        account matched at the company's budget Control Level. As in
        tbip_budget_check_dashboard, at Group / Sub Group level each budget
        line reports the whole group's consumption, so it is taken once per
        (target, segment combination)."""
        self = self.with_context(show_parent_account=True)
        BudgetLine = self.env['budget.lines']
        user = self.env.user
        warnings = []
        level = self.env.company.control_level
        level = level if level in BUDGET_CONTROL_LEVELS else 'account'
        line_field, account_field = BUDGET_CONTROL_LEVELS[level]

        def allowed(number):
            field = 'allowed_segment%s_ids' % number
            return getattr(user, field).ids if field in user._fields else []

        domain = [
            ('budget_id.state', '=', 'approved'),
            ('budget_id.fiscal_year_id', '=', fiscal_year.id),
        ]
        orgs = list(org_ids or [])
        allowed_orgs = allowed(ORGANISATION_SEGMENT)
        if allowed_orgs:
            orgs = [o for o in orgs if o in allowed_orgs] if orgs else allowed_orgs
        if orgs:
            domain.append(('segment1', 'in', orgs))
        # Exact combination: a chosen segment must be on the line, a segment
        # left on "All" (or "none") must be blank on it.
        for number in range(2, 11):
            value = (segments or {}).get(str(number), (segments or {}).get(number))
            if value and value != 'none':
                value = int(value)
                ids = allowed(number)
                if ids and value not in ids:
                    domain.append(('id', '=', 0))
                domain.append(('segment%s' % number, '=', value))
            else:
                domain.append(('segment%s' % number, '=', False))
        if account_ids:
            accounts = self.env['account.account'].sudo().browse(account_ids).exists()
            if account_field:
                targets = accounts.mapped(account_field)
                if not targets:
                    warnings.append(_(
                        'The budget Control Level is %(level)s, but the chosen account has '
                        'no %(level)s: no budget line can match it.',
                        level=_(BUDGET_LEVEL_LABELS[level])))
                domain.append((line_field, 'in', targets.ids))
            else:
                domain.append(('account_id', 'in', accounts.ids))

        lines = BudgetLine.search(domain)
        has_savings = 'savings_amount' in BudgetLine._fields
        totals = dict.fromkeys(
            ('distributed', 'allocated', 'savings', 'practical', 'commitment', 'obligation'), 0.0)
        seen = set()
        for line in lines:
            totals['distributed'] += line.approved_amount or 0.0
            totals['allocated'] += line.planned_amount or 0.0
            if has_savings:
                totals['savings'] += line.savings_amount or 0.0
            if level != 'account':
                key = (line[line_field].id,) + tuple(
                    line['segment%s' % n].id for n in range(1, 11))
                if key in seen:
                    continue
                seen.add(key)
            totals['practical'] += line.practical_amount or 0.0
            # tbip_budget_control: encum is labelled Commitment, commit Obligation.
            totals['commitment'] += line.encum or 0.0
            totals['obligation'] += line.commit or 0.0
        consumed = totals['practical'] + totals['commitment'] + totals['obligation']
        if not lines:
            warnings.append(_('No approved budget line matches this exact combination.'))
        return dict(
            totals,
            unallocated=totals['distributed'] - totals['allocated'],
            consumed=consumed,
            available=totals['allocated'] - consumed,
            consumed_pct=round(self._pct(consumed, totals['allocated'])) if totals['allocated'] else 0,
            budget_lines=len(lines),
            has_savings=has_savings,
            control_level_label=_(BUDGET_LEVEL_LABELS[level]),
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # Future fiscal years
    #
    # A multi-year contract commits money in later fiscal years too, as lines
    # dated in those years. The position itself stays on the selected year;
    # these helpers read what is already committed after it.
    # ------------------------------------------------------------------

    def _future_domain(self, company, fiscal_year, org_ids, segments, segment_map,
                       account_ids):
        """The position domain for every date after the selected fiscal year."""
        domain = self._position_domain(
            company, fiscal_year, org_ids, segments, segment_map, account_ids)
        domain = [c for c in domain if not (isinstance(c, tuple) and c[0] == 'date')]
        domain.append(('date', '>', fiscal_year.date_to))
        return domain

    def _future_fiscal_years(self, company, fiscal_year):
        """The company's fiscal years after ``fiscal_year``, oldest first."""
        return self.env['account.fiscal.year'].search([
            ('company_id', '=', company.id),
            ('date_from', '>', fiscal_year.date_to),
        ], order='date_from')

    def _future_year_of(self, date, fiscal_years):
        """(key, name, date_from) of the future year a line date falls in: its
        fiscal year, or the calendar year when no fiscal year is defined yet."""
        for fy in fiscal_years:
            if fy.date_from <= date <= fy.date_to:
                return fy.id, fy.name or str(date.year), fy.date_from
        return 'y%s' % date.year, str(date.year), date.replace(month=1, day=1)

    def _future_row(self, key, name, date_from, totals, count):
        figures = self._amounts_from_totals(totals, dict.fromkeys(TYPE_SEQUENCE, 0))
        return {
            'id': key,
            'name': name,
            'date_from': fields.Date.to_string(date_from) if date_from else '',
            'committed': abs(figures['commitment']),
            'released': abs(figures['commitment_released']),
            'commitment_open': figures['commitment_open'],
            'obligated': abs(figures['obligation']),
            'obligation_open': figures['obligation_open'],
            'balance': figures['balance'],
            'movements': count,
        }

    def _future_position(self, company, fiscal_year, org_ids, segments, segment_map,
                         account_ids):
        """Commitments and obligations of the years after ``fiscal_year``,
        one row per year, plus a total row."""
        lines = self.env['account.analytic.line'].search(self._future_domain(
            company, fiscal_year, org_ids, segments, segment_map, account_ids))
        fiscal_years = self._future_fiscal_years(company, fiscal_year)
        years = {}
        total = dict.fromkeys(TYPE_SEQUENCE, 0.0)
        for line in lines:
            key, name, date_from = self._future_year_of(line.date, fiscal_years)
            bucket = years.get(key)
            if not bucket:
                bucket = years[key] = {
                    'key': key, 'name': name, 'date_from': date_from,
                    'totals': dict.fromkeys(TYPE_SEQUENCE, 0.0), 'count': 0,
                }
            type_key = self._classify(line)
            bucket['totals'][type_key] += line.amount
            bucket['count'] += 1
            total[type_key] += line.amount
        rows = [
            self._future_row(b['key'], b['name'], b['date_from'], b['totals'], b['count'])
            for b in sorted(years.values(), key=lambda b: b['date_from'])
        ]
        return {
            'rows': rows,
            'total': self._future_row(False, _('Total'), False, total, len(lines)),
            'count': len(rows),
        }

    @api.model
    def fetch_future_movements(self, fiscal_year_id, tier1_id=False, organisation_id=False,
                               segments=None, account_ids=None, future_year=False):
        """Every commitment/obligation line dated after the selected fiscal
        year, in the same scope as fetch_position, oldest first.
        ``future_year``: a future row's id (a fiscal year id, or 'y<year>'
        for a year with no fiscal year) to list that year only."""
        self = self.with_context(show_parent_account=True)
        fiscal_year = self.env['account.fiscal.year'].browse(fiscal_year_id).exists()
        if not fiscal_year:
            return {'movements': [], 'count': 0}
        company = self.env.company
        Account = self.env['account.analytic.account']
        tier1 = Account.browse(tier1_id).exists() if tier1_id else Account
        direct_only = (organisation_id == 'direct')
        organisation = (False if direct_only else
                        Account.browse(organisation_id).exists() if organisation_id else Account)
        branch, _includes = self._scope_organisations(tier1, organisation, direct_only=direct_only)
        account_ids = [a for a in (account_ids or []) if a]
        domain = self._future_domain(
            company, fiscal_year, branch.ids, segments or {}, self._segment_map(), account_ids)
        if future_year:
            if isinstance(future_year, str) and future_year.startswith('y'):
                year = int(future_year[1:])
                domain += [('date', '>=', '%s-01-01' % year), ('date', '<=', '%s-12-31' % year)]
            else:
                fy = self.env['account.fiscal.year'].browse(int(future_year)).exists()
                if fy:
                    domain += [('date', '>=', fy.date_from), ('date', '<=', fy.date_to)]
        lines = self.env['account.analytic.line'].search(domain, order='date asc, id asc')
        columns = self._analytic_columns()
        return {
            'movements': self._with_group_fields(
                [self._combination_item_vals(line, columns, set()) for line in lines],
                lines, self._segment_map()),
            'count': len(lines),
        }

    @api.model
    def fetch_position(self, fiscal_year_id, tier1_id=False, organisation_id=False,
                       segments=None, account_ids=None, movement_limit=None,
                       since_line_id=False):
        """The whole position for one organisational scope and combination.

        Totals are accumulated while scanning the lines, and only the movements
        actually shown are turned into row dicts — a ministry-wide scope can be
        thousands of lines, and building a dict for each of them to add four
        numbers would be the slowest thing on the screen.
        """
        # Commitment/obligation lines can sit on parent (view) accounts;
        # tbip_account_parent hides those without this context and reading
        # them raises an AccessError.
        self = self.with_context(show_parent_account=True)
        if not fiscal_year_id:
            return {'error': _('Please select a Fiscal Year.')}
        fiscal_year = self.env['account.fiscal.year'].browse(fiscal_year_id).exists()
        if not fiscal_year:
            return {'error': _('That fiscal year no longer exists.')}

        company = self.env.company
        Account = self.env['account.analytic.account']
        tier1 = Account.browse(tier1_id).exists() if tier1_id else Account
        
        direct_only = (organisation_id == 'direct')
        if direct_only:
            organisation = False
        else:
            organisation = Account.browse(organisation_id).exists() if organisation_id else Account

        branch, includes = self._scope_organisations(tier1, organisation, direct_only=direct_only)
        segment_map = self._segment_map()
        account_ids = [a for a in (account_ids or []) if a]
        segments = segments or {}

        domain = self._position_domain(
            company, fiscal_year, branch.ids, segments, segment_map, account_ids,
        )
        lines = self.env['account.analytic.line'].search(domain, order='date desc, id desc')

        spec = self._organisation_spec()
        org_column = spec['column'] if spec else False

        # One scan: per-type totals overall, per-type totals per organisation,
        # and the distinct documents behind each type for the rail.
        totals = dict.fromkeys(TYPE_SEQUENCE, 0.0)
        counts = dict.fromkeys(TYPE_SEQUENCE, 0)

        documents = {key: set() for key in TYPE_SEQUENCE}
        per_org = {}
        # Commitments grouped by Source of Fund.
        fund_number, fund_column = self._fund_segment(segment_map)
        per_fund = {}

        for line in lines:
            type_key = self._classify(line)
            amount = line.amount
            totals[type_key] += amount
            counts[type_key] += 1

            source = self._source_of(line)
            if source['model'] and source['id']:
                documents[type_key].add((source['model'], source['id']))

            org = line[org_column] if org_column else False
            key = org.id if org else False
            bucket = per_org.get(key)
            if not bucket:
                bucket = per_org[key] = {
                    'id': key,
                    'name': org.display_name if org else _('(no organisation)'),
                    'totals': dict.fromkeys(TYPE_SEQUENCE, 0.0),
                }
            bucket['totals'][type_key] += amount

            if fund_column:
                fund = line[fund_column]
                fkey = fund.id if fund else 'none'
                fbucket = per_fund.get(fkey)
                if not fbucket:
                    fbucket = per_fund[fkey] = {
                        'key': fkey,
                        'name': fund.display_name if fund else _('(no Source of Fund)'),
                        'totals': dict.fromkeys(TYPE_SEQUENCE, 0.0),
                        'count': 0,
                    }
                fbucket['totals'][type_key] += amount
                fbucket['count'] += 1

        kpis = self._amounts_from_totals(totals, counts)
        fund_rows = sorted(
            (self._future_row(b['key'], b['name'], False, b['totals'], b['count'])
             for b in per_fund.values()),
            key=lambda row: (row['id'] == 'none', row['name']))

        # Organisation summary: one row per organisation directly under the
        # scope (a ministry, or a direct child of the chosen organisation),
        # each with the organisations below it that have movements.
        rows = self._organisation_tree(
            per_org, (tier1 if direct_only else organisation or tier1))

        # Every organisation row is returned and the client pages through them.
        # There are hundreds at most, they are small, and paging in the browser
        # means the expanded view needs no second call.

        # Movements: newest first, and only the ones shown become row dicts.
        # A limit of 0 asks for all of them — what the expanded view sends.
        limit = None if movement_limit == 0 else (movement_limit or self.RECENT_MOVEMENTS)
        columns = self._analytic_columns()
        recent = self._with_group_fields([
            self._combination_item_vals(line, columns, set())
            for line in lines[:limit]
        ], lines[:limit], segment_map)
        
        # The running balance of the newest item must exactly match the total balance.
        # We work backwards from the newest item to the oldest.
        running = kpis['balance']
        for item in recent:
            item['running_balance'] = running
            running -= item['signed_amount']

        rail = []
        for key in (TYPE_COMMITMENT, TYPE_COMMITMENT_RELEASE,
                    TYPE_OBLIGATION, TYPE_OBLIGATION_SETTLE):
            rail.append({
                'key': key,
                'label': self._type_labels()[key],
                'movements': counts[key],
                'documents': len(documents[key]),
                'amount': abs(totals[key]),
            })

        warnings = []
        if not lines:
            warnings.append(_("No movement matches this scope."))

        # Snapshot comparison: max_line_id marks this reading (line ids only
        # grow), and with ``since_line_id`` the movements created after a
        # snapshot are returned, newest first.
        max_line_id = max(lines.ids) if lines else 0
        changes, changes_count = [], 0
        if since_line_id:
            since_line_id = int(since_line_id)
            new_lines = lines.filtered(lambda l: l.id > since_line_id).sorted('id', reverse=True)
            changes_count = len(new_lines)
            shown = new_lines[:self.SNAPSHOT_CHANGES]
            changes = self._with_group_fields([
                self._combination_item_vals(line, columns, set())
                for line in shown
            ], shown, segment_map)

        currency = company.currency_id
        return {
            'scope': {
                'tier1': {'id': tier1.id, 'name': tier1.display_name or ''},
                'organisation': ({'id': organisation.id,
                                  'name': organisation.display_name or ''}
                                 if organisation else False),
                'includes': includes,
                'fiscal_year': {'id': fiscal_year.id, 'name': fiscal_year.name or ''},
                'segment_count': len([
                    n for n, v in segments.items()
                    if v and int(n) != ORGANISATION_SEGMENT
                ]) + (1 if organisation or tier1 else 0),
                'account_count': len(account_ids),
                'as_of': fields.Date.to_string(fields.Date.context_today(self)) or '',
                'company': company.display_name or '',
            },
            'currency': {
                'id': currency.id,
                'symbol': currency.symbol or '',
                'position': currency.position or 'before',
                'decimals': currency.decimal_places,
            },
            'rail': rail,
            'kpis': kpis,
            'organisations': {
                'rows': rows,
                'total': self._amounts_from_totals(
                    totals, dict.fromkeys(TYPE_SEQUENCE, 0)),
                'count': len(rows),
                'per_page': self.ORGANISATION_PAGE,
            },
            'movements': recent,
            'movement_count': len(lines),
            'funds': {
                'segment': fund_number,
                'rows': fund_rows,
                'total': self._future_row(False, _('Total'), False, totals, len(lines)),
                'count': len(fund_rows),
            },
            # Budget of the exact combination: the chosen organisation itself
            # (Tier 1 itself for "direct"), else every organisation in scope.
            'budget': self._budget_balance(
                fiscal_year,
                (tier1.ids if direct_only else organisation.ids)
                if (direct_only or organisation) else branch.ids,
                segments, account_ids),
            'future': self._future_position(
                company, fiscal_year, branch.ids, segments, segment_map, account_ids),
            'type_labels': self._type_labels(),
            'warnings': warnings,
            'max_line_id': max_line_id,
            'changes': changes,
            'changes_count': changes_count,
        }

    # ------------------------------------------------------------------
    # Public API — bill view
    # ------------------------------------------------------------------

    @api.model
    def fetch_lifecycle(self, bill_reference, move_id=False, fiscal_year_only=False):
        """Full commitment/obligation lifecycle for one vendor bill.

        Two readings of the same bill are returned. ``items`` is the document
        trail — the movements this bill is wired to, through its purchase order
        and its reconciled payments. ``combination`` is the budget position the
        bill posts to (fiscal year + account + segment 1..10) and every
        commitment and obligation standing against it, whichever source raised
        them.

        ``move_id`` short-circuits the search and is used by the client when
        the user picks one bill out of several partial matches.
        ``fiscal_year_only`` clamps the combination to the fiscal year the bill
        posts into; left off, every movement on the position is returned
        whatever its date.
        """
        # Commitment/obligation lines can sit on parent (view) accounts;
        # tbip_account_parent hides those without this context and reading
        # them raises an AccessError.
        self = self.with_context(show_parent_account=True)
        Move = self.env['account.move']

        if move_id:
            move = Move.browse(move_id).exists()
            if not move or move.move_type not in BILL_TYPES:
                return {'error': _('That vendor bill no longer exists.')}
            if move.state != 'posted':
                return {'error': _('%s is not posted.') % move.name}
        else:
            bill_reference = (bill_reference or '').strip()
            if not bill_reference:
                return {'error': _('Please provide a Bill Reference.')}

            matches = self._find_bill(bill_reference)
            if not matches:
                _logger.info(
                    "Lifecycle dashboard: no vendor bill matches reference %r.",
                    bill_reference,
                )
                return {'error': _('No Vendor Bill found matching: %s') % bill_reference}
            if len(matches) > 1:
                # Let the user disambiguate instead of picking one at random.
                _logger.info(
                    "Lifecycle dashboard: reference %r matches %s bills %s.",
                    bill_reference, len(matches), matches.ids,
                )
                return {'candidates': [{
                    'id': m.id,
                    'name': m.name,
                    'ref': m.ref or '',
                    'partner': m.partner_id.display_name or '',
                    'date': fields.Date.to_string(m.invoice_date or m.date) or '',
                    'amount': m.amount_total,
                } for m in matches]}
            move = matches

        columns = self._analytic_columns()
        AnalyticLine = self.env['account.analytic.line']
        items = []

        # 1. Purchase order line(s) and order(s) behind the bill.
        if getattr(move, 'contract_id', False):
            po_lines = move.contract_id.order_line
        else:
            po_lines = move.invoice_line_ids.mapped('purchase_line_id')
        po_ids = po_lines.mapped('order_id')

        # 2. Payment moves reconciled against the bill (standard Odoo
        #    reconciliation covers both payments and credit notes). Cash-basis
        #    entries are deliberately left out: the obligation is settled by the
        #    payment itself, and counting the cash-basis entry the bill spawns
        #    would report the same settlement twice.
        payment_moves = (
            move.line_ids.mapped('matched_debit_ids.debit_move_id')
            | move.line_ids.mapped('matched_credit_ids.credit_move_id')
        ).mapped('move_id')

        # A. PO encumbrance -> commitment raised.
        #    Scoped to ONLY the purchase lines present on this bill, preventing
        #    over-fetching if a PO has 10 lines but the bill only covers 1.
        #
        #    move_line_id must be empty. A bill line created from a purchase
        #    order inherits purchase_line_id, so the bill's own encumbrance
        #    release also matches the order filter and would be returned here
        #    as well as by query B — the same movement counted once as
        #    commitment raised and once as commitment released. Only a genuine
        #    PO encumbrance has no journal item behind it.
        #    Three queries, one list. The lines are collected first and the rows
        #    built afterwards, so every movement carries the same fields however
        #    it was found — source, related document, match badge, signed amount.
        trail = AnalyticLine.browse()

        if po_lines:
            trail |= AnalyticLine.search([
                ('purchase_line_id', 'in', po_lines.ids),
                ('is_encumbrance', '=', True),
                ('move_line_id', '=', False),
            ])

        # B. Bill: encumbrance reversal + obligation.
        trail |= AnalyticLine.search([
            ('move_line_id.move_id', '=', move.id),
            '|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
        ])

        # C. Payment commitment -> obligation settled.
        if payment_moves:
            trail |= AnalyticLine.search([
                ('move_line_id.move_id', 'in', payment_moves.ids),
                '|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
            ])

        # 3. Lifecycle order, then a running balance over the whole cycle.

        direct_ids = set(trail.ids)
        items = [
            self._combination_item_vals(line, columns, direct_ids, move)
            for line in trail
        ]
        items.sort(key=lambda item: (TYPE_SEQUENCE[item['type']], item['date'], item['id']))
        running = 0.0
        for item in items:
            running += item['signed_amount']
            item['running_balance'] = running

        # 4. KPIs — this bill's own, over the movements listed above and nothing
        #    else. The combination's figures are reported separately and stay
        #    labelled as the position's, so the cards can never describe a
        #    different set of rows than the table beneath them.
        kpis = self._combination_amounts(items)

        # Per stage, net of what that stage raised and released. Counting by
        # type instead would misplace a purchase order's own release, which is
        # a released commitment posted at the PO stage.
        stage_totals = dict.fromkeys((STAGE_PO, STAGE_BILL, STAGE_PAYMENT), 0.0)
        stage_counts = dict.fromkeys((STAGE_PO, STAGE_BILL, STAGE_PAYMENT), 0)
        for item in items:
            stage_totals[item['stage']] += item['signed_amount']
            stage_counts[item['stage']] += 1

        # 5. The same bill read as a budget position rather than a document.
        combination = self._fetch_combination(
            move, columns, direct_ids, fiscal_year_only=fiscal_year_only,
        )

        currency = move.currency_id
        payment_states = dict(
            move._fields['payment_state']._description_selection(self.env)
        )
        move_states = dict(
            move._fields['state']._description_selection(self.env)
        )

        return {
            'bill': {
                'id': move.id,
                'reference': move.name,
                'ref': move.ref or '',
                'vendor': move.partner_id.display_name or '',
                'date': fields.Date.to_string(move.invoice_date or move.date) or '',
                'amount': move.amount_total,
                'state': move.state,
                'state_label': move_states.get(move.state, '') or move.state,
                'payment_state': move.payment_state or '',
                'payment_state_label': payment_states.get(move.payment_state, '') or _('Not Paid'),
                'po_references': [{'id': po.id, 'name': po.name} for po in po_ids],
                'payment_references': [
                    {'id': m.origin_payment_id.id or m.id,
                     'model': 'account.payment' if m.origin_payment_id else 'account.move',
                     'name': m.origin_payment_id.name or m.name}
                    for m in payment_moves
                ],
            },
            'currency': {
                'id': currency.id,
                'symbol': currency.symbol or '',
                'position': currency.position or 'before',
                'decimals': currency.decimal_places,
            },
            'stages': {
                STAGE_PO: {
                    'reached': bool(po_ids),
                    'amount': stage_totals[STAGE_PO],
                    'count': stage_counts[STAGE_PO],
                },
                STAGE_BILL: {
                    'reached': True,
                    'amount': stage_totals[STAGE_BILL],
                    'count': stage_counts[STAGE_BILL],
                },
                STAGE_PAYMENT: {
                    'reached': bool(payment_moves),
                    'amount': stage_totals[STAGE_PAYMENT],
                    'count': stage_counts[STAGE_PAYMENT],
                },
            },
            # Open figures are magnitudes and the balance is their sum, not a
            # flat sum of the rows — see _combination_amounts for why.
            'kpis': kpis,
            'type_labels': self._type_labels(),
            'items': items,
            'combination': combination,
        }

    # ------------------------------------------------------------------
    # Favourite searches
    # ------------------------------------------------------------------
    # Stored as ir.filters on this model, so they follow the user from one
    # browser to another and can be shared: a private favourite has the user,
    # a shared one none (Odoo's rules: everybody reads shared filters, only
    # the owner deletes). The scope itself sits in ``context`` under
    # FAVOURITE_KEY as a Python literal. Same scheme as the Commitment &
    # Obligation Ledger.

    FAVOURITE_KEY = 'dashboard_search'

    @api.model
    def _favourite_domain(self):
        return [('model_id', '=', self._name), ('action_id', '=', False)]

    @api.model
    def get_favourites(self):
        favourites = []
        for record in self.env['ir.filters'].search(self._favourite_domain(), order='name'):
            try:
                search = ast.literal_eval(record.context or '{}').get(self.FAVOURITE_KEY)
            except (ValueError, SyntaxError):
                search = None
            if not isinstance(search, dict):
                continue
            favourites.append({
                'id': record.id,
                'name': record.name,
                'shared': not record.user_id,
                'mine': record.user_id == self.env.user or (
                    not record.user_id and record.create_uid == self.env.user),
                'search': search,
            })
        return favourites

    @api.model
    def save_favourite(self, name, search, shared=False):
        """Save the scope under ``name``; a favourite of the same name and
        visibility is replaced."""
        name = (name or '').strip()
        if not name:
            raise UserError(_('Please give the favourite a name.'))
        if not isinstance(search, dict):
            raise UserError(_('Nothing to save.'))
        user_id = False if shared else self.env.user.id
        Filters = self.env['ir.filters']
        vals = {
            'name': name,
            'model_id': self._name,
            'user_id': user_id,
            'domain': '[]',
            'context': repr({self.FAVOURITE_KEY: search}),
        }
        existing = Filters.search(self._favourite_domain() + [
            ('name', '=', name), ('user_id', '=', user_id)], limit=1)
        if existing:
            existing.write(vals)
        else:
            Filters.create(vals)
        return self.get_favourites()

    @api.model
    def delete_favourite(self, favourite_id):
        record = self.env['ir.filters'].browse(int(favourite_id)).exists()
        if not record or record.model_id != self._name:
            return self.get_favourites()
        # Odoo lets a user delete only filters with their own user; a shared
        # favourite (no user) may still be deleted by whoever created it.
        if not record.user_id and record.create_uid == self.env.user:
            record = record.sudo()
        elif record.user_id != self.env.user and not self.env.user.has_group('base.group_erp_manager'):
            raise UserError(_('Only the person who saved this favourite can delete it.'))
        record.unlink()
        return self.get_favourites()
