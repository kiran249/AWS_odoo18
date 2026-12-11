from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class BudgetAdjustmentT1(models.Model):
    _name = "budget.adjustment.t1"
    _inherit = ["budget.adjustment.t1", "tier.validation"]

    contingency_move_ids = fields.Many2many(
        'account.move',
        'budget_adjustment_contingency_move_rel',
        'adjustment_id',
        'move_id',
        string='Contingency Entries',
        readonly=True,
    )

    surrender_move_ids = fields.Many2many(
        'account.move',
        'budget_adjustment_surrender_move_rel',
        'adjustment_id',
        'move_id',
        string='Surrender Entries',
        readonly=True,
    )

    contingency_move_count = fields.Integer(
        compute='_compute_move_counts'
    )

    surrender_move_count = fields.Integer(
        compute='_compute_move_counts'
    )

    contingency_status = fields.Selection([
        ('open', 'Open'),
        ('approved', 'Approved'),
        ('returned', 'Returned')
    ], compute='_compute_entry_status', store=True)

    surrender_status = fields.Selection([
        ('open', 'Open'),
        ('approved', 'Approved'),
        ('returned', 'Returned')
    ], compute='_compute_entry_status', store=True)

    contingency_balance = fields.Monetary(
        string="Contingency Balance",
        compute="_compute_account_balances",
        currency_field="currency_id",
        store=False,
    )

    surrender_balance = fields.Monetary(
        string="Surrender Balance",
        compute="_compute_account_balances",
        currency_field="currency_id",
        store=False,
    )
        
    @api.depends()
    def _compute_account_balances(self):
        AccountMoveLine = self.env['account.move.line']

        contingency_account = self.env['account.account'].search([
            ('is_contingency', '=', True)
        ], limit=1)

        surrender_account = self.env['account.account'].search([
            ('is_surrender', '=', True)
        ], limit=1)

        for rec in self:
            rec.contingency_balance = 0.0
            rec.surrender_balance = 0.0

            if contingency_account:
                lines = AccountMoveLine.search([
                    ('account_id', '=', contingency_account.id),
                    ('parent_state', '=', 'posted'),
                ])
                rec.contingency_balance = abs(sum(
                    line.credit - line.debit
                    for line in lines
                ))

            if surrender_account:
                lines = AccountMoveLine.search([
                    ('account_id', '=', surrender_account.id),
                    ('parent_state', '=', 'posted'),
                ])
                rec.surrender_balance = abs(sum(
                    line.credit - line.debit
                    for line in lines
                ))

    @api.depends(
        'contingency_move_ids.state',
        'surrender_move_ids.state'
    )
    def _compute_entry_status(self):
        for rec in self:

            # Contingency
            if rec.contingency_move_ids:
                if all(move.state == 'posted' for move in rec.contingency_move_ids):
                    rec.contingency_status = 'approved'
                else:
                    rec.contingency_status = 'open'
            else:
                rec.contingency_status = False

            # Surrender
            if rec.surrender_move_ids:
                if all(move.state == 'posted' for move in rec.surrender_move_ids):
                    rec.surrender_status = 'approved'
                else:
                    rec.surrender_status = 'open'
            else:
                rec.surrender_status = False

    @api.depends('contingency_move_ids', 'surrender_move_ids')
    def _compute_move_counts(self):
        for rec in self:
            rec.contingency_move_count = len(rec.contingency_move_ids)
            rec.surrender_move_count = len(rec.surrender_move_ids)

    def action_view_contingency_moves(self):
        self.ensure_one()

        return {
            'name': _('Contingency Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.contingency_move_ids.ids)],
            'context': {'create': False},
        }


    def action_view_surrender_moves(self):
        self.ensure_one()

        return {
            'name': _('Surrender Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.surrender_move_ids.ids)],
            'context': {'create': False},
        }
    

    def action_approve(self):
        res = super().action_approve()

        contingency_journal = self.env['account.journal'].search([
            ('is_contingency', '=', True)
        ], limit=1)

        surrender_journal = self.env['account.journal'].search([
            ('is_surrender', '=', True)
        ], limit=1)

        contingency_account = self.env['account.account'].search([
            ('is_contingency', '=', True)
        ], limit=1)

        surrender_account = self.env['account.account'].search([
            ('is_surrender', '=', True)
        ], limit=1)

        if not contingency_journal:
            raise ValidationError(_("Please configure a Contingency Journal."))

        if not surrender_journal:
            raise ValidationError(_("Please configure a Surrender Journal."))

        if not contingency_account:
            raise ValidationError(_("Please configure a Contingency Account."))

        if not surrender_account:
            raise ValidationError(_("Please configure a Surrender Account."))

        for rec in self:
            # Skip if entries were already created
            if rec.contingency_move_ids or rec.surrender_move_ids:
                continue

            contingency_moves = self.env['account.move']
            surrender_moves = self.env['account.move']

            # ==========================
            # Contingency
            # ==========================
            contingency_lines = rec.to_line_ids.filtered(
                lambda l: l.contingency > 0
            )

            for line in contingency_lines:
                move = self.env['account.move'].create({
                    'move_type': 'entry',
                    'journal_id': contingency_journal.id,
                    'date': fields.Date.context_today(self),
                    'ref': '%s - Contingency' % (rec.display_name or rec.name),
                    'budget_adjustment_t1_line_id': line.id,


                    'segment1': line.segment1.id,
                    'segment2': line.segment2.id,
                    'segment3': line.segment3.id,
                    'segment4': line.segment4.id,
                    'segment5': line.segment5.id,
                    'segment6': line.segment6.id,
                    'segment7': line.segment7.id,
                    'segment8': line.segment8.id,
                    'segment9': line.segment9.id,
                    'segment10': line.segment10.id,

                    'line_ids': [
                        (0, 0, {
                            'name': line.segment1.display_name or '',
                            'account_id': line.account_id.id,
                            'debit': line.contingency,
                            'credit': 0.0,
                        }),
                        (0, 0, {
                            'name': line.segment1.display_name or '',
                            'account_id': contingency_account.id,
                            'debit': 0.0,
                            'credit': line.contingency,
                        }),
                    ],
                })

                contingency_moves |= move

            # ==========================
            # Surrender
            # ==========================
            surrender_lines = rec.to_line_ids.filtered(
                lambda l: l.surrendered_budget > 0
            )

            for line in surrender_lines:
                move = self.env['account.move'].create({
                    'move_type': 'entry',
                    'journal_id': surrender_journal.id,
                    'date': fields.Date.context_today(self),
                    'ref': '%s - Surrender' % (rec.display_name or rec.name),
                    'budget_adjustment_t1_line_id': line.id,


                    'segment1': line.segment1.id,
                    'segment2': line.segment2.id,
                    'segment3': line.segment3.id,
                    'segment4': line.segment4.id,
                    'segment5': line.segment5.id,
                    'segment6': line.segment6.id,
                    'segment7': line.segment7.id,
                    'segment8': line.segment8.id,
                    'segment9': line.segment9.id,
                    'segment10': line.segment10.id,

                    'line_ids': [
                        (0, 0, {
                            'name': line.segment1.display_name or '',
                            'account_id': line.account_id.id,
                            'debit': line.surrendered_budget,
                            'credit': 0.0,
                        }),
                        (0, 0, {
                            'name': line.segment1.display_name or '',
                            'account_id': surrender_account.id,
                            'debit': 0.0,
                            'credit': line.surrendered_budget,
                        }),
                    ],
                })

                surrender_moves |= move

            rec.write({
                'contingency_move_ids': [(6, 0, contingency_moves.ids)],
                'surrender_move_ids': [(6, 0, surrender_moves.ids)],
            })

        return res
        