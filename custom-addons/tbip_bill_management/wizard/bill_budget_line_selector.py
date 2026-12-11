from odoo import api, fields, models, _
from odoo.exceptions import UserError
from lxml import etree

SEGMENT_FIELDS = ['segment%s' % i for i in range(1, 11)]


class BillBudgetLineSelector(models.TransientModel):
    """Pop-up listing the approved allocated budget lines a bill line can be
    charged to: the fiscal year of the bill date, the bill's organisation and
    its child units, any balance (zero / negative included). Ticking one sets
    the line's account and analytic distribution."""
    _name = 'bill.budget.line.selector'
    _description = 'Bill Line - Budget Line Selector'

    move_line_id = fields.Many2one(
        'account.move.line', required=True, ondelete='cascade')
    row_ids = fields.One2many(
        'bill.budget.line.selector.row', 'selector_id', string='Budget Lines')
    selected_line_id = fields.Many2one('budget.lines', string='Selected Budget Line')
    empty_message = fields.Char(compute='_compute_empty_message')

    @api.depends('move_line_id')
    def _compute_empty_message(self):
        for wizard in self:
            move = wizard.move_line_id.move_id
            fiscal_year = self.env['account.fiscal.year'].search([
                ('company_id', '=', move.company_id.id),
                ('date_from', '<=', move.invoice_date),
                ('date_to', '>=', move.invoice_date),
            ], limit=1) if move.invoice_date else False
            wizard.empty_message = _(
                "No approved allocated budget line for fiscal year %(fy)s and %(org)s "
                "(or its child units).",
                fy=fiscal_year.name if fiscal_year else move.invoice_date or '',
                org=move.segment1.display_name or '')

    @api.onchange('row_ids')
    def _onchange_single_selection(self):
        """Only one budget line can be ticked: ticking a line unticks the
        previously ticked one."""
        ticked = self.row_ids.filtered('selected')
        if len(ticked) > 1:
            keep = ticked.filtered(
                lambda r: r.budget_line_id != self.selected_line_id)[:1] or ticked[:1]
            (ticked - keep).selected = False
            ticked = keep
        self.selected_line_id = ticked.budget_line_id

    @api.model
    def _available_budget_lines(self, move_line):
        move = move_line.move_id
        if not move.segment1 or not move.invoice_date:
            return self.env['budget.lines']
        date_from, date_to = move._budget_fiscal_range()
        domain = [
            ('budget_id.state', '=', 'approved'),
            ('budget_id.company_id', '=', move.company_id.id),
            ('account_id', '!=', False),
            ('date_from', '<=', date_to),
            ('date_to', '>=', date_from),
            ('segment1', 'child_of', move.segment1.id),
        ]
        return self.env['budget.lines'].with_context(
            show_parent_account=True).search(domain, order='account_id, id')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line = self.env['account.move.line'].browse(res.get('move_line_id'))
        if line.exists():
            res['row_ids'] = [
                (0, 0, {'budget_line_id': b.id, 'selected': b == line.picked_budget_line_id})
                for b in self._available_budget_lines(line)]
            res['selected_line_id'] = line.picked_budget_line_id.id
        return res

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        """Label each segment column with its analytic plan name and hide the
        segments the company does not use (same rule as on contract / PO lines)."""
        res = super().get_view(view_id, view_type, **options)
        if view_type != 'form':
            return res
        arch = etree.fromstring(res['arch'])
        plans = {p.segments: p.name for p in self.env['account.analytic.plan'].sudo().search(
            [('segments', '!=', False)])}
        for fname in SEGMENT_FIELDS:
            for node in arch.xpath("//field[@name='row_ids']//field[@name='%s']" % fname):
                if fname in plans:
                    node.set('string', plans[fname])
                else:
                    node.set('column_invisible', '1')
        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    def action_apply(self):
        self.ensure_one()
        # budget_line_id is a hidden column and may be dropped from the save
        # payload; recover it by position (same order as when the pop-up opened).
        available = self._available_budget_lines(self.move_line_id)
        picked = self.env['budget.lines']
        for idx, row in enumerate(self.row_ids):
            if row.selected:
                picked |= row.budget_line_id or (
                    available[idx] if idx < len(available) else picked)
        if len(picked) != 1:
            raise UserError(_("Tick exactly one budget line."))
        self.move_line_id._apply_picked_budget_line(picked)
        return {'type': 'ir.actions.act_window_close'}

    def action_clear(self):
        """Remove the pick: the line follows the bill's header segments again."""
        self.ensure_one()
        self.move_line_id._clear_picked_budget_line()
        return {'type': 'ir.actions.act_window_close'}


class BillBudgetLineSelectorRow(models.TransientModel):
    _name = 'bill.budget.line.selector.row'
    _description = 'Bill Line - Budget Line Selector Row'

    selector_id = fields.Many2one(
        'bill.budget.line.selector', required=True, ondelete='cascade')
    selected = fields.Boolean(string='Select')
    budget_line_id = fields.Many2one('budget.lines', readonly=True)
    account_id = fields.Many2one(related='budget_line_id.account_id', string='Budget Code')
    segment1 = fields.Many2one(related='budget_line_id.segment1')
    segment2 = fields.Many2one(related='budget_line_id.segment2')
    segment3 = fields.Many2one(related='budget_line_id.segment3')
    segment4 = fields.Many2one(related='budget_line_id.segment4')
    segment5 = fields.Many2one(related='budget_line_id.segment5')
    segment6 = fields.Many2one(related='budget_line_id.segment6')
    segment7 = fields.Many2one(related='budget_line_id.segment7')
    segment8 = fields.Many2one(related='budget_line_id.segment8')
    segment9 = fields.Many2one(related='budget_line_id.segment9')
    segment10 = fields.Many2one(related='budget_line_id.segment10')
    currency_id = fields.Many2one(related='budget_line_id.currency_id')
    planned_amount = fields.Monetary(related='budget_line_id.planned_amount', string='Allocated')
    balance = fields.Monetary(related='budget_line_id.balance', string='Balance')
    practical_amount = fields.Monetary(related='budget_line_id.practical_amount', string='Actual')
    commit = fields.Monetary(related='budget_line_id.commit', string='Obligations')
    encum = fields.Monetary(related='budget_line_id.encum', string='Commitments')
