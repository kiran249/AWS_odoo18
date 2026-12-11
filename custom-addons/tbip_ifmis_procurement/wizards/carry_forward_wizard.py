from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ProcurementPlanCarryForwardWizard(models.TransientModel):
    """Pick which of last year's unexecuted plan lines go into this plan
    (CRP2-T06-12). Only ticked lines are added, and only those are blocked in
    the previous year."""
    _name = 'procurement.plan.carry.forward.wizard'
    _description = 'Fetch Pending from Previous Year'

    plan_id = fields.Many2one('procurement.plan', required=True, readonly=True,
                              ondelete='cascade')
    previous_plan_ids = fields.Many2many(
        'procurement.plan', string='Previous-Year Plans', readonly=True)
    line_ids = fields.One2many(
        'procurement.plan.carry.forward.wizard.line', 'wizard_id', string='Lines')
    currency_id = fields.Many2one(related='plan_id.currency_id')
    selected_count = fields.Integer(compute='_compute_selected')
    selected_amount = fields.Monetary(compute='_compute_selected',
                                      currency_field='currency_id')

    @api.depends('line_ids.selected', 'line_ids.estimated_amounts')
    def _compute_selected(self):
        for wiz in self:
            chosen = wiz.line_ids.filtered('selected')
            wiz.selected_count = len(chosen)
            wiz.selected_amount = sum(chosen.mapped('estimated_amounts'))

    def action_select_all(self):
        self.ensure_one()
        self.line_ids.write({'selected': True})
        return self._reopen()

    def action_clear_all(self):
        self.ensure_one()
        self.line_ids.write({'selected': False})
        return self._reopen()

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _("Fetch Pending from Previous Year"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_confirm(self):
        self.ensure_one()
        plan = self.plan_id
        if plan.state != 'draft':
            raise UserError(_(
                "Previous-year items can only be pulled while the plan is in Draft."))
        chosen = self.line_ids.filtered('selected').mapped('source_line_id')
        if not chosen:
            raise UserError(_("Tick at least one line to add to the plan."))
        # Someone may have used or pulled a line since the list was opened.
        still_free = plan._carry_forward_candidates(self.previous_plan_ids)
        gone = chosen - still_free
        if gone:
            raise UserError(_(
                "These lines are no longer available (a purchase order or contract "
                "was raised on them, or they were carried forward elsewhere): %s. "
                "Close this window and fetch again."
            ) % ', '.join(gone.mapped('display_name')))
        plan._carry_forward_lines(chosen)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}


class ProcurementPlanCarryForwardWizardLine(models.TransientModel):
    _name = 'procurement.plan.carry.forward.wizard.line'
    _description = 'Fetch Pending from Previous Year - Line'

    wizard_id = fields.Many2one('procurement.plan.carry.forward.wizard',
                                required=True, ondelete='cascade')
    selected = fields.Boolean(string='Add')
    source_line_id = fields.Many2one('procurement.plan.line', string='Line',
                                     required=True, readonly=True)
    source_plan_id = fields.Many2one(related='source_line_id.plan_id',
                                     string='Previous-Year Plan')
    budget_code_id = fields.Many2one(related='source_line_id.budget_code_id')
    description = fields.Text(related='source_line_id.description')
    qty = fields.Float(related='source_line_id.qty')
    currency_id = fields.Many2one(related='source_line_id.currency_id')
    estimated_amounts = fields.Monetary(related='source_line_id.estimated_amounts',
                                        currency_field='currency_id')
