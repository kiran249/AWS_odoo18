# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from lxml import etree
import json


SEGMENT_MAP = {
    'account_id': 'segment6',
    'x_plan2_id': 'segment1',
    'x_plan4_id': 'segment3',
    'x_plan5_id': 'segment4',
    'x_plan6_id': 'segment5',
}

# Bill types (bill.type.bill_type) that identify vendor bills raised
# directly against a PO/Contract when purchase_line linkage is absent
# on the invoice line (defensive fallback only - purchase_line_id is
# the primary signal for 'general').
GENERAL_BILL_TYPES = {'contract_bill', 'contract_advance_bill', 'advance_bill'}


class CommitmentEntry(models.Model):
    _name = 'commitment.entry'
    _description = 'Commitment / Obligations Register'
    _order = 'id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)

    _sql_constraints = [
        ('uniq_fy_type_company',
         'UNIQUE(fiscal_year_id, commitment_source_type, company_id)',
         'A Commitment/Obligations Register already exists for this Fiscal Year and Commitment Type.'),
    ]

    fiscal_year_id = fields.Many2one('account.fiscal.year', required=True)
    commitment_source_type = fields.Selection([
        ('general', 'General (PO / Contract)'),
        ('salary_allowance', 'Salary and Allowance'),
        ('debt', 'Debt'),
        ('other_expenditure', 'Other Expenditure'),
    ], required=True, default='general',
        help="Only lines classified as this type are pulled in on Fetch.")
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id', readonly=True)

    line_ids = fields.One2many('commitment.entry.line', 'commitment_id')

    total_encumbrance = fields.Monetary(
        compute='_compute_totals', currency_field='currency_id')
    total_commitment = fields.Monetary(
        compute='_compute_totals', currency_field='currency_id')
    total_practical = fields.Monetary(
        compute='_compute_totals', currency_field='currency_id')

    @api.depends('line_ids.encumbrance_amount', 'line_ids.commitment_amount',
                 'line_ids.practical_amount')
    def _compute_totals(self):
        for rec in self:
            rec.total_encumbrance = sum(rec.line_ids.mapped('encumbrance_amount'))
            rec.total_commitment = sum(rec.line_ids.mapped('commitment_amount'))
            rec.total_practical = sum(rec.line_ids.mapped('practical_amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('commitment.entry') or _('New')
        return super().create(vals_list)

    @api.model
    def get_views(self, views, options=None):
        # unchanged from current implementation
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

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

            for node in arch.xpath('//field'):
                field_name = node.get('name')
                if not field_name:
                    continue
                if not field_name.startswith('segment'):
                    continue
                if field_name == 'segment1_domain':
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set('column_invisible', '1')
                    node.set('invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set('string', plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    pass
                else:
                    allowed_field = f'allowed_{field_name}_ids'
                    allowed_values = getattr(
                        user, allowed_field, self.env['account.analytic.account']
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

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res

    # ------------------------------------------------------------------
    # Fetch — full recompute of line_ids for this record's scope, same
    # upsert-by-key pattern as annual.cash.plan.fetch_from_budget().
    # ------------------------------------------------------------------
    def action_fetch_commitments(self):
        self.ensure_one()
        AnalyticLine = self.env['account.analytic.line']

        domain = [
            ('company_id', '=', self.company_id.id),
            ('date', '>=', self.fiscal_year_id.date_from),
            ('date', '<=', self.fiscal_year_id.date_to),
            '|', ('is_encumbrance', '=', True), ('is_commitment', '=', True),
        ]
        candidates = AnalyticLine.search(domain)
        if not candidates:
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Nothing to fetch'),
                        'message': _('No encumbrance/commitment lines found for this scope.'),
                        'type': 'info',
                        'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},},
            }

        groups = {}
        skipped = 0
        for al in candidates:
            role, source_type = self._classify(al)
            if not role or source_type != self.commitment_source_type:
                skipped += 1
                continue

            seg_vals = {dest: getattr(al, src).id for src, dest in SEGMENT_MAP.items()}
            key = tuple([source_type] + [seg_vals[dest] for dest in sorted(SEGMENT_MAP.values())]
                        + [al.general_account_id.id])
            bucket = groups.setdefault(key, {
                'source_type': source_type,
                'segment_vals': seg_vals,
                'account_id': al.general_account_id.id,
                'lines': {'encumbrance': AnalyticLine, 'commitment': AnalyticLine, 'practical': AnalyticLine},
            })
            bucket['lines'][role] |= al

        existing_by_key = {
            tuple([l.commitment_source_type] + [getattr(l, dest).id for dest in sorted(SEGMENT_MAP.values())]
                + [l.general_account_id.id]): l
            for l in self.line_ids
        }

        Line = self.env['commitment.entry.line']
        for key, bucket in groups.items():
            vals = self._build_line_vals(bucket)
            existing = existing_by_key.get(key)
            if existing:
                existing.write(vals)
            else:
                Line.create({'commitment_id': self.id, **vals})

        msg = _('%(n)s line(s) matched, %(g)s bucket(s) in the table.') % {
            'n': len(candidates) - skipped, 'g': len(groups)}
        if skipped:
            msg += _(' %(s)s line(s) skipped (unclassified or different type).') % {'s': skipped}

        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _('Commitments fetched'), 'message': msg, 'type': 'success',  'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},},
        }

    def _build_line_vals(self, bucket):
        enc, com, prac = bucket['lines']['encumbrance'], bucket['lines']['commitment'], bucket['lines']['practical']
        source_type = bucket['source_type']

        pos = self.env['purchase.order']
        schedules = self.env['debt.commitment.schedule']
        for al in enc:
            if source_type == 'general' and al.purchase_line_id:
                pos |= al.purchase_line_id.order_id
            elif source_type == 'debt':
                if al.debt_schedule_id:
                    schedules |= al.debt_schedule_id
                elif al.move_line_id.move_id.debt_schedule_id:
                    schedules |= al.move_line_id.move_id.debt_schedule_id

        bills = com.mapped('move_line_id.move_id').filtered(
            lambda m: m.move_type in ('in_invoice', 'in_refund'))

        payments = self.env['account.payment']
        for al in prac:
            move = al.move_line_id.move_id
            if move.move_type == 'entry' and move.tax_cash_basis_rec_id:
                partial = move.tax_cash_basis_rec_id
                pay_move = (partial.debit_move_id.move_id
                            if partial.credit_move_id.move_id == move.tax_cash_basis_origin_move_id
                            else partial.credit_move_id.move_id)
                payment = self.env['account.payment'].search([('move_id', '=', pay_move.id)], limit=1)
                if payment:
                    payments |= payment

        return {
            'commitment_source_type': source_type,
            'general_account_id': bucket['account_id'],
            **bucket['segment_vals'],
            'encumbrance_amount': sum(enc.mapped('amount')),
            'commitment_amount': sum(com.mapped('amount')),
            'practical_amount': sum(prac.mapped('amount')),
            'po_ids': [(6, 0, pos.ids)],
            'debt_schedule_ids': [(6, 0, schedules.ids)],
            'bill_ids': [(6, 0, bills.ids)],
            'payment_ids': [(6, 0, payments.ids)],
            # New: raw analytic item references, per role, for direct drill-down.
            'encumbrance_analytic_line_ids': [(6, 0, enc.ids)],
            'commitment_analytic_line_ids': [(6, 0, com.ids)],
            'practical_analytic_line_ids': [(6, 0, prac.ids)],
        }

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------
    def _get_move_source_type(self, move):
        """Resolve which of the 4 commitment source types a vendor bill
        (or its cash-basis origin bill) belongs to. Returns False for
        bill types out of scope (pension, off-budget, contingent liability)."""
        if not move:
            return False
        if move.is_debt or move.bill_type == 'debt_repayment':
            return 'debt'
        if move.bill_type == 'payroll_bill':
            return 'salary_allowance'
        if move.bill_type == 'disaster_bill':
            return 'other_expenditure'
        if move.invoice_line_ids.purchase_line_id:
            return 'general'
        if move.bill_type in GENERAL_BILL_TYPES:
            return 'general'
        return False

    def _classify(self, al):
        # ---------------- Encumbrance ----------------
        if al.is_encumbrance:
            if al.purchase_line_id:
                return 'encumbrance', 'general'
            if al.debt_schedule_id:
                return 'encumbrance', 'debt'
            if al.move_line_id:
                source_type = self._get_move_source_type(al.move_line_id.move_id)
                if source_type:
                    return 'encumbrance', source_type
            return False, False

        # ---------------- Commitment / Practical ----------------
        if al.is_commitment:
            move = al.move_line_id.move_id
            if not move:
                return False, False

            if move.move_type in ('in_invoice', 'in_refund'):
                source_type = self._get_move_source_type(move)
                if source_type:
                    return 'commitment', source_type
                return False, False

            if move.move_type == 'entry' and move.tax_cash_basis_origin_move_id:
                origin = move.tax_cash_basis_origin_move_id
                source_type = self._get_move_source_type(origin)
                if source_type:
                    return 'practical', source_type
                return False, False

        return False, False


class CommitmentEntryLine(models.Model):
    _name = 'commitment.entry.line'
    _description = 'Commitment / Obligation Register Line (segment combination + account bucket)'
    _order = 'id'

    commitment_id = fields.Many2one('commitment.entry', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='commitment_id.currency_id', readonly=True)

    commitment_source_type = fields.Selection([
        ('general', 'General'),
        ('salary_allowance', 'Salary and Allowance'),
        ('other_expenditure', 'Other Expenditure'),
        ('debt', 'Debt'),
    ], required=True)

    segment1  = fields.Many2one('account.analytic.account', string='Segment 1')
    segment2  = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3  = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4  = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5  = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6  = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7  = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8  = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9  = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')
    general_account_id = fields.Many2one('account.account', string='Account')

    encumbrance_amount = fields.Monetary(currency_field='currency_id')
    commitment_amount = fields.Monetary(currency_field='currency_id')
    practical_amount = fields.Monetary(currency_field='currency_id')

    # --- Legacy derived-document sources (kept, methods still usable) ---
    po_ids = fields.Many2many('purchase.order', string='Encumbrance Sources (General)')
    debt_schedule_ids = fields.Many2many('debt.commitment.schedule', string='Encumbrance Sources (Debt)')
    bill_ids = fields.Many2many('account.move', string='Commitment Sources')
    payment_ids = fields.Many2many('account.payment', string='Practical Sources')
 

    po_count = fields.Integer(compute='_compute_counts')
    debt_schedule_count = fields.Integer(compute='_compute_counts')
    bill_count = fields.Integer(compute='_compute_counts')
    payment_count = fields.Integer(compute='_compute_counts')

    # --- New: direct analytic item references, per role ---
    encumbrance_analytic_line_ids = fields.Many2many(
        'account.analytic.line', 'commitment_line_enc_analytic_rel',
        'line_id', 'analytic_id', string='Encumbrance Analytic Items')
    commitment_analytic_line_ids = fields.Many2many(
        'account.analytic.line', 'commitment_line_com_analytic_rel',
        'line_id', 'analytic_id', string='Commitment Analytic Items')
    practical_analytic_line_ids = fields.Many2many(
        'account.analytic.line', 'commitment_line_prac_analytic_rel',
        'line_id', 'analytic_id', string='Practical Analytic Items')

    encumbrance_analytic_count = fields.Integer(compute='_compute_counts')
    commitment_analytic_count = fields.Integer(compute='_compute_counts')
    practical_analytic_count = fields.Integer(compute='_compute_counts')

    @api.depends('po_ids', 'debt_schedule_ids', 'bill_ids', 'payment_ids',
                 'encumbrance_analytic_line_ids',
                 'commitment_analytic_line_ids', 'practical_analytic_line_ids')
    def _compute_counts(self):
        for rec in self:
            rec.po_count = len(rec.po_ids)
            rec.debt_schedule_count = len(rec.debt_schedule_ids)
            rec.bill_count = len(rec.bill_ids)
            rec.payment_count = len(rec.payment_ids)
            rec.encumbrance_analytic_count = len(rec.encumbrance_analytic_line_ids)
            rec.commitment_analytic_count = len(rec.commitment_analytic_line_ids)
            rec.practical_analytic_count = len(rec.practical_analytic_line_ids)

    # --- Legacy drill-down to source documents (kept for future use) ---
    def action_view_encumbrance_entries(self):
        self.ensure_one()
        if self.commitment_source_type == 'debt':
            return {'type': 'ir.actions.act_window', 'name': _('Encumbrance Sources (Debt Schedules)'),
                    'res_model': 'debt.commitment.schedule', 'view_mode': 'list,form',
                    'domain': [('id', 'in', self.debt_schedule_ids.ids)]}
        return {'type': 'ir.actions.act_window', 'name': _('Encumbrance Sources (PO/Contract)'),
                'res_model': 'purchase.order', 'view_mode': 'list,form',
                'domain': [('id', 'in', self.po_ids.ids)]}

    def action_view_commitment_entries(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Commitment Sources'),
                'res_model': 'account.move', 'view_mode': 'list,form',
                'domain': [('id', 'in', self.bill_ids.ids)]}

    def action_view_practical_entries(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Practical Sources'),
                'res_model': 'account.payment', 'view_mode': 'list,form',
                'domain': [('id', 'in', self.payment_ids.ids)]}

    # --- New: drill-down straight to the analytic items ---
    def action_view_encumbrance_analytic_items(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Encumbrance Analytic Items'),
                'res_model': 'account.analytic.line', 'view_mode': 'list,form',
                'domain': [('id', 'in', self.encumbrance_analytic_line_ids.ids)],
                'context': {'create': False}}

    def action_view_commitment_analytic_items(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Commitment Analytic Items'),
                'res_model': 'account.analytic.line', 'view_mode': 'list,form',
                'domain': [('id', 'in', self.commitment_analytic_line_ids.ids)],
                'context': {'create': False}}

    def action_view_practical_analytic_items(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Practical Analytic Items'),
                'res_model': 'account.analytic.line', 'view_mode': 'list,form',
                'domain': [('id', 'in', self.practical_analytic_line_ids.ids)],
                'context': {'create': False}}

    @api.model
    def get_views(self, views, options=None):
        # unchanged from current implementation
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        ctx_tier = self.env.context.get('default_tier') or ''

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

            for node in arch.xpath('//field'):
                field_name = node.get('name')
                if not field_name:
                    continue
                if not field_name.startswith('segment'):
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set('column_invisible', '1')
                    node.set('invisible', '1')
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set('string', plan.name or field_name.capitalize())

                if field_name == 'segment1':
                    domain_parts = [
                        "('block_entries','=',False)",
                        "('plan_id.segments','=','segment1')",
                    ]
                    if ctx_tier == 'tier1':
                        domain_parts.append("('tier_type_id.tier','=','1')")
                    elif ctx_tier == 'tier2':
                        domain_parts.append("('tier_type_id.tier','=','2')")
                    node.set('domain', '[' + ','.join(domain_parts) + ']')
                else:
                    allowed_field = f'allowed_{field_name}_ids'
                    allowed_values = getattr(
                        user, allowed_field, self.env['account.analytic.account']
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

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res