from odoo import api, fields, models, _
from odoo.exceptions import UserError
from lxml import etree

SEGMENT_FIELDS = ['segment%s' % i for i in range(1, 11)]


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    def action_open_budget_line_selector(self):
        """Open the allocated budget line picker for this contract / PO line."""
        self.ensure_one()
        if not self.fiscal_year:
            raise UserError(_("Set the Fiscal Year on the line first."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Select Budget Line'),
            'res_model': 'purchase.budget.line.selector',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_line_id': self.id},
        }


class PurchaseBudgetLineSelector(models.TransientModel):
    """Pop-up listing the approved allocated budget lines a contract / PO line
    can be charged to: the line's fiscal year, the order's organisation and its
    child units. Ticking one fills the line's segments and budget code, so the
    user need not know the segment combination."""
    _name = 'purchase.budget.line.selector'
    _description = 'Contract / PO Line - Budget Line Selector'

    order_line_id = fields.Many2one(
        'purchase.order.line', required=True, ondelete='cascade')
    row_ids = fields.One2many(
        'purchase.budget.line.selector.row', 'selector_id', string='Budget Lines')
    selected_line_id = fields.Many2one('budget.lines', string='Selected Budget Line')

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
    def _available_budget_lines(self, order_line):
        fy = order_line.fiscal_year
        domain = [
            ('budget_id.state', '=', 'approved'),
            ('account_id', '!=', False),
            ('date_from', '<=', fy.date_to),
            ('date_to', '>=', fy.date_from),
        ]
        org = order_line.order_id.segment1
        if org:
            domain.append(('segment1', 'child_of', org.id))
        return self.env['budget.lines'].with_context(
            show_parent_account=True).search(domain, order='account_id, id')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line = self.env['purchase.order.line'].browse(res.get('order_line_id'))
        if line.exists():
            res['row_ids'] = [
                (0, 0, {'budget_line_id': b.id})
                for b in self._available_budget_lines(line)]
        return res

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        """Label each segment column with its analytic plan name and hide the
        segments the company does not use (same rule as the order lines)."""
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
        available = self._available_budget_lines(self.order_line_id)
        picked = self.env['budget.lines']
        for idx, row in enumerate(self.row_ids):
            if row.selected:
                picked |= row.budget_line_id or (
                    available[idx] if idx < len(available) else picked)
        if len(picked) != 1:
            raise UserError(_("Tick exactly one budget line."))
        self._apply_budget_line(picked)
        return {'type': 'ir.actions.act_window_close'}

    def _apply_budget_line(self, budget_line):
        vals = {f: budget_line[f].id for f in SEGMENT_FIELDS}
        vals['budget_code_id'] = budget_line.account_id.id
        self.order_line_id.write(vals)


class PurchaseBudgetLineSelectorRow(models.TransientModel):
    _name = 'purchase.budget.line.selector.row'
    _description = 'Contract / PO Line - Budget Line Selector Row'

    selector_id = fields.Many2one(
        'purchase.budget.line.selector', required=True, ondelete='cascade')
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
