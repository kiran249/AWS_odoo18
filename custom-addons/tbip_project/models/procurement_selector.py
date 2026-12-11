from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ProcurementPlanLine(models.Model):
    _inherit = 'procurement.plan.line'

    budget_combination_id = fields.Many2one(
        'project.budget.combination', string='Budget Combination', copy=False,
        help="The project budget combination this line was pulled from "
             "(used to avoid picking the same combination twice).")

    def _selector_project(self):
        """The project this line refers to: the selected Project Code, the (legacy)
        ad hoc project, or the project whose analytic account is the line's
        Project segment (segment6)."""
        self.ensure_one()
        if 'project_ref_id' in self._fields and self.project_ref_id:
            return self.project_ref_id
        if self.adhoc_project_id:
            return self.adhoc_project_id
        if self.segment6:
            return self.env['project.project'].search(
                [('account_id', '=', self.segment6.id)], limit=1)
        return self.env['project.project']

    def action_open_project_selector(self):
        """Open the combination picker for this line's project."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Select Combination'),
            'res_model': 'procurement.project.selector',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_line_id': self.id},
        }


class ProcurementProjectSelector(models.TransientModel):
    """Pop-up to pull a project's budget combination(s) onto procurement plan
    lines. The project is taken from the line; its (unused) combinations are
    listed in a table with all segments and a checkbox per row. The current line
    is filled with the first ticked combination and a new line is created for
    each additional one. Combinations already used on the plan are excluded."""
    _name = 'procurement.project.selector'
    _description = 'Procurement Plan Line - Combination Selector'

    line_id = fields.Many2one(
        'procurement.plan.line', string='Plan Line', required=True,
        ondelete='cascade')
    project_id = fields.Many2one('project.project', string='Project')
    combo_line_ids = fields.One2many(
        'procurement.project.selector.line', 'selector_id',
        string='Combinations')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line = self.env['procurement.plan.line'].browse(res.get('line_id'))
        if line and line.exists():
            project = line._selector_project()
            res['project_id'] = project.id
            res['combo_line_ids'] = [
                (0, 0, {'combination_id': c.id})
                for c in self._available_combinations(line, project)
            ]
        return res

    @api.model
    def _available_combinations(self, line, project):
        used = line.plan_id.line_ids.mapped('budget_combination_id')
        combos = project.budget_combination_ids - used
        # Multi-year projects have one combination per fiscal year; the plan pulls
        # only the combinations for its own fiscal year (combinations without a
        # fiscal year - e.g. legacy rows - are always available).
        fy = line.plan_id.fiscal_year
        if fy:
            combos = combos.filtered(
                lambda c: not c.fiscal_year_id or c.fiscal_year_id == fy)
        return combos

    @api.onchange('project_id')
    def _onchange_project_id(self):
        combos = self._available_combinations(self.line_id, self.project_id)
        self.combo_line_ids = [(5, 0, 0)] + [
            (0, 0, {'combination_id': c.id}) for c in combos]

    def _combination_vals(self, combo):
        # Write each combination value into the segment slot the COMPANY config
        # assigns to that role (org/program/geo/source/project), not hardcoded
        # segment numbers - so it is correct on any segment layout.
        company = self.env.company
        vals = {
            'budget_code_id': combo.budget_code_id.id,
            'estimated_amounts': combo.amount,
            'budget_combination_id': combo.id,
        }
        role_value = [
            (company.project_org_plan_id, combo.department_id),
            (company.project_programme_plan_id, combo.program_id),
            (company.project_geo_plan_id, combo.geo_segment_id),
            (company.project_funding_plan_id, combo.funding_agency_id),
            (company.project_analytic_plan_id, combo.account_id),
        ]
        for plan, value in role_value:
            if plan and plan.segments:
                vals[plan.segments] = value.id if value else False
        # Show the Project on pulled lines too (combination's project).
        Line = self.env['procurement.plan.line']
        if 'project_ref_id' in Line._fields and combo.project_id:
            vals['project_ref_id'] = combo.project_id.id
        return vals

    def action_apply(self):
        self.ensure_one()
        # `selected` is a visible field and always round-trips; `combination_id`
        # is a hidden column and (on some Odoo 18 builds) is dropped from the
        # save payload, so we recover it by position. The row order always
        # matches _available_combinations(), which is deterministic and
        # unchanged between opening the wizard and applying it.
        project = self.line_id._selector_project()
        available = self._available_combinations(self.line_id, project)
        combos = self.env['project.budget.combination']
        for idx, row in enumerate(self.combo_line_ids):
            if not row.selected:
                continue
            combo = row.combination_id or (
                available[idx] if idx < len(available) else False)
            if combo:
                combos |= combo
        if not combos:
            raise UserError(_(
                "Tick at least one combination to pull onto the plan."))
        Line = self.env['procurement.plan.line']
        plan = self.line_id.plan_id
        seq = max(plan.line_ids.mapped('sequence') or [0])
        # If the originating line is an Ad Hoc Project line, carry the ad hoc
        # link onto every line pulled from the same project so they all show the
        # Ad Hoc Project (not just the first one).
        adhoc = self.line_id.adhoc_project_id
        combos = list(combos)
        # Only fill the originating line if it has NOT already been populated from
        # a combination. Never overwrite a line that already carries one - earlier
        # selections stay persistent and only change if the line is deleted. Any
        # remaining selections each become their own new line.
        target = self.line_id
        if not target.budget_combination_id and combos:
            target.write(self._combination_vals(combos.pop(0)))
        for combo in combos:
            seq += 1
            vals = self._combination_vals(combo)
            vals.update({'plan_id': plan.id, 'sequence': seq})
            if adhoc:
                vals['adhoc_project_id'] = adhoc.id
            Line.create(vals)
        return {'type': 'ir.actions.act_window_close'}


class ProcurementProjectSelectorLine(models.TransientModel):
    """One selectable row in the combination picker table - mirrors a project
    budget combination with all its segments and a tick box."""
    _name = 'procurement.project.selector.line'
    _description = 'Procurement Plan Line - Combination Selector Row'

    selector_id = fields.Many2one(
        'procurement.project.selector', ondelete='cascade')
    combination_id = fields.Many2one(
        'project.budget.combination', ondelete='cascade')
    selected = fields.Boolean(string='Select')
    currency_id = fields.Many2one(related='combination_id.currency_id')
    account_id = fields.Many2one(
        related='combination_id.account_id', string='Project')
    department_id = fields.Many2one(
        related='combination_id.department_id', string='Organization')
    program_id = fields.Many2one(
        related='combination_id.program_id', string='Program')
    geo_segment_id = fields.Many2one(
        related='combination_id.geo_segment_id', string='Geo-Location')
    funding_agency_id = fields.Many2one(
        related='combination_id.funding_agency_id', string='Source of Fund')
    fiscal_year_id = fields.Many2one(
        related='combination_id.fiscal_year_id', string='Fiscal Year')
    budget_code_id = fields.Many2one(
        related='combination_id.budget_code_id', string='Budget Code')
    percentage = fields.Float(
        related='combination_id.percentage', string='%')
    amount = fields.Monetary(
        related='combination_id.amount', string='Amount',
        currency_field='currency_id') 
    