from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

SEGMENT_FIELDS = ['segment%s' % i for i in range(1, 11)]


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _budget_fiscal_range(self):
        """(date_from, date_to) of the fiscal year of the bill date; the bill
        date itself when no fiscal year is defined. (False, False) without date."""
        self.ensure_one()
        if not self.invoice_date:
            return False, False
        fiscal_year = self.env['account.fiscal.year'].search([
            ('company_id', '=', self.company_id.id),
            ('date_from', '<=', self.invoice_date),
            ('date_to', '>=', self.invoice_date),
        ], limit=1)
        if fiscal_year:
            return fiscal_year.date_from, fiscal_year.date_to
        return self.invoice_date, self.invoice_date

    @api.constrains('segment1', 'invoice_date')
    def _check_picked_budget_lines(self):
        """A picked budget line must still belong to the bill's organisation (or
        a child unit) and to the fiscal year of the bill date."""
        for move in self.filtered(lambda m: m.move_type == 'in_invoice'):
            move.invoice_line_ids._check_picked_budget_line_matches_bill()

    @api.onchange('segment1', 'invoice_date')
    def _onchange_clear_invalid_picked_budget_lines(self):
        """Organisation or bill date changed: drop the picks that no longer fit
        (the lines go back to the header segments and product account) and say so."""
        stale = self.invoice_line_ids.filtered(
            lambda l: l.picked_budget_line_id and l._picked_budget_line_mismatch())
        if not stale:
            return
        names = ', '.join(stale.mapped(lambda l: l.product_id.display_name or l.name or '?'))
        stale.picked_budget_line_id = False
        stale._compute_account_id()
        return {'warning': {
            'title': _("Budget lines cleared"),
            'message': _("The picked budget line no longer matches the organisation or "
                         "fiscal year on: %s. Pick the budget line again.", names),
        }}


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    # Budget line chosen with "Select Budget Line" (technical, not shown).
    # Copied, so a refund / duplicate of the bill keeps the line's combination
    # instead of being recomputed from the header segments.
    # Not named budget_line_id: that is the computed budget-check field from
    # tbip_advance_bill_creation.
    picked_budget_line_id = fields.Many2one(
        'budget.lines', string='Picked Budget Line', copy=True,
        help="Allocated budget line picked for this bill line. While set, the "
             "line keeps its own analytic distribution instead of the header segments.")

    def action_open_budget_line_selector(self):
        """Open the allocated budget line picker for this bill line."""
        self.ensure_one()
        move = self.move_id
        if move.move_type != 'in_invoice':
            raise UserError(_("The budget line can only be picked on vendor bills."))
        if move.state != 'draft':
            raise UserError(_("The budget line can only be picked on a draft bill."))
        if move.milestone_id:
            raise UserError(_("This bill takes its analytic distribution from the contract milestone."))
        if not move.segment1:
            raise UserError(_("Set the Organisation on the bill first."))
        if not move.invoice_date:
            raise UserError(_("Set the Bill Date first: it decides the fiscal year."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Select Budget Line'),
            'res_model': 'bill.budget.line.selector',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_line_id': self.id},
        }

    def _apply_picked_budget_line(self, budget_line):
        """Charge this line to budget_line: its account and its segment
        combination (as the analytic distribution, 100%)."""
        self.ensure_one()
        account = budget_line.account_id
        self.write({
            'picked_budget_line_id': budget_line.id,
            'analytic_distribution': self._budget_line_distribution(budget_line),
            'account_id': self._budget_posting_account(account).id,
            'real_account_id': account.id,
        })

    def _clear_picked_budget_line(self):
        """Drop the pick: the line follows the header segments again and gets
        its product's default account back."""
        self.write({'picked_budget_line_id': False})
        self._compute_account_id()

    @api.model
    def _budget_line_distribution(self, budget_line):
        """Segment combination as an analytic distribution, same key format as
        the header segments (tbip_base): 'seg1_id,seg2_id,...': 100."""
        key = ','.join(str(budget_line[f].id) for f in SEGMENT_FIELDS if budget_line[f])
        return {key: 100} if key else {}

    def _budget_posting_account(self, account):
        """Same rule as tbip_accounting_method._compute_account_id: on cash /
        modified-cash companies, vendor bill lines post to the interim account
        and keep the real (budget) account in real_account_id."""
        company = self.move_id.company_id
        if (self.move_id.move_type in ('in_invoice', 'in_refund')
                and company.accounting_method in ('cash_basis', 'modified_cash')
                and company.tax_exigibility
                and company.account_cash_basis_base_account_id):
            return company.account_cash_basis_base_account_id
        return account

    def _picked_budget_line_mismatch(self):
        """Why the picked budget line no longer fits the bill (organisation or
        fiscal year), or False when it still fits."""
        self.ensure_one()
        move, budget_line = self.move_id, self.picked_budget_line_id
        if not budget_line:
            return False
        if not move.segment1 or budget_line.segment1 not in self.env[
                'account.analytic.account'].search([('id', 'child_of', move.segment1.id)]):
            return _("its budget line (%(code)s, %(org)s) is not under the bill's "
                     "organisation %(bill_org)s",
                     code=budget_line.account_id.display_name,
                     org=budget_line.segment1.display_name,
                     bill_org=move.segment1.display_name)
        date_from, date_to = move._budget_fiscal_range()
        if date_from and not (budget_line.date_from <= date_to
                              and budget_line.date_to >= date_from):
            return _("its budget line (%(code)s) is for %(start)s - %(end)s, not the "
                     "fiscal year of the bill date",
                     code=budget_line.account_id.display_name,
                     start=budget_line.date_from, end=budget_line.date_to)
        return False

    @api.constrains('picked_budget_line_id')
    def _check_picked_budget_line_matches_bill(self):
        for line in self.filtered(
                lambda l: l.picked_budget_line_id and l.move_id.move_type == 'in_invoice'):
            reason = line._picked_budget_line_mismatch()
            if reason:
                raise ValidationError(_(
                    "Line \"%(line)s\": %(reason)s. Pick the budget line again or clear it.",
                    line=line.product_id.display_name or line.name or '',
                    reason=reason))

    @api.onchange('product_id')
    def _onchange_product_clear_picked_budget_line(self):
        # Show the reset straight away in the form (account and header analytic).
        if self.picked_budget_line_id:
            self.picked_budget_line_id = False

    @api.depends('picked_budget_line_id')
    def _compute_analytic_distribution(self):
        # A picked budget line wins over the header segments: the line keeps the
        # budget line's combination when the header segments change. Clearing
        # the pick recomputes the line from the header again.
        picked = self.filtered('picked_budget_line_id')
        for line in picked:
            line.analytic_distribution = self._budget_line_distribution(
                line.picked_budget_line_id)
        others = self - picked
        if others:
            super(AccountMoveLine, others)._compute_analytic_distribution()

    def write(self, vals):
        # A new product means a new account: drop the pick so the line follows
        # the header segments again.
        if ('product_id' in vals and 'picked_budget_line_id' not in vals
                and self.filtered('picked_budget_line_id')):
            vals = dict(vals, picked_budget_line_id=False)
        return super().write(vals)
