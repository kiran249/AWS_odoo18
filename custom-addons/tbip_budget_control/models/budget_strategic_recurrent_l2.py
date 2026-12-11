from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree
import json


class BudgetStrategicRecurrentL2(models.Model):
    _name = 'budget.strategic.recurrent.l2'
    _description = 'Strategic Recurrent L2'
    _inherit = ['mail.thread']
    _rec_name = 'name'

    name = fields.Char(string="Reference", compute='_compute_name', store=True)
    expenditure_line_id = fields.Many2one(
        'budget.strategic.ceiling.line.expenditure',
        string="Expenditure Line", ondelete='cascade')

    l2_variance = fields.Monetary(
        string="Variance", currency_field='currency_id',
        compute='_compute_l2_variance', store=True)
    l2_variance_plus1 = fields.Monetary(
        string="Variance (+1)", currency_field='currency_id',
        compute='_compute_l2_variance', store=True)
    l2_variance_plus2 = fields.Monetary(
        string="Variance (+2)", currency_field='currency_id',
        compute='_compute_l2_variance', store=True)

    @api.depends(
        'l2_line_ids.proposed_amount', 'planned_amount',
        'l2_line_plus1_ids.proposed_amount', 'planned_amount_plus1',
        'l2_line_plus2_ids.proposed_amount', 'planned_amount_plus2',
    )
    def _compute_l2_variance(self):
        for rec in self:
            rec.l2_variance = (rec.planned_amount or 0.0) - sum(rec.l2_line_ids.mapped('proposed_amount'))
            rec.l2_variance_plus1 = (rec.planned_amount_plus1 or 0.0) - sum(rec.l2_line_plus1_ids.mapped('proposed_amount'))
            rec.l2_variance_plus2 = (rec.planned_amount_plus2 or 0.0) - sum(rec.l2_line_plus2_ids.mapped('proposed_amount'))

    @api.depends('expenditure_line_id',
                 'expenditure_line_id.budget_ceiling_type_id',
                 'expenditure_line_id.strategic_ceiling_expenditure_id.name')
    def _compute_name(self):
        for rec in self:
            line = rec.expenditure_line_id
            ceiling_ref = (
                line.strategic_ceiling_expenditure_id.name
                if line and line.strategic_ceiling_expenditure_id else '')
            type_name = (
                line.budget_ceiling_type_id.name
                if line and line.budget_ceiling_type_id else '')
            parts = [p for p in [ceiling_ref, type_name] if p]
            rec.name = " - ".join(parts) or _("Recurrent L2")

    company_id = fields.Many2one(
        'res.company', related='expenditure_line_id.company_id',
        store=True, readonly=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True)

    planned_amount = fields.Monetary(
        string="Planned Amount",
        related='expenditure_line_id.planned_amount', readonly=True)
    planned_amount_plus1 = fields.Monetary(
        string="Planned Amount (+1)",
        related='expenditure_line_id.plus_1_projected_amount', readonly=True)
    planned_amount_plus2 = fields.Monetary(
        string="Planned Amount (+2)",
        related='expenditure_line_id.plus_2_projected_amount', readonly=True)
    parent_state = fields.Selection(
        related='expenditure_line_id.strategic_ceiling_expenditure_id.state',
        string="Parent Status", readonly=True)

    # ---------------- NEW: fiscal year + dynamic year labels ----------------
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        related='expenditure_line_id.strategic_ceiling_expenditure_id.fiscal_year_id',
        string="Budget Year", readonly=True)

    planned_amount_label = fields.Char(compute='_compute_year_labels')
    planned_amount_plus1_label = fields.Char(compute='_compute_year_labels')
    planned_amount_plus2_label = fields.Char(compute='_compute_year_labels')
    l2_variance_label = fields.Char(compute='_compute_year_labels')
    l2_variance_plus1_label = fields.Char(compute='_compute_year_labels')
    l2_variance_plus2_label = fields.Char(compute='_compute_year_labels')

    @api.depends('fiscal_year_id', 'fiscal_year_id.date_from', 'fiscal_year_id.date_to')
    def _compute_year_labels(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            def lbl(offset, text):
                if year:
                    return f"{year + offset} {text}"
                return f"{text} (+{offset})" if offset else text

            rec.planned_amount_label = lbl(0, _("Planned Amount"))
            rec.planned_amount_plus1_label = lbl(1, _("Planned Amount"))
            rec.planned_amount_plus2_label = lbl(2, _("Planned Amount"))
            rec.l2_variance_label = lbl(0, _("Variance"))
            rec.l2_variance_plus1_label = lbl(1, _("Variance"))
            rec.l2_variance_plus2_label = lbl(2, _("Variance"))
    # ------------------------------------------------------------------------

    l2_line_ids = fields.One2many(
        'budget.strategic.recurrent.l2.line', 'l2_id', string="L2 Lines",
        domain=[('year_type', '=', 'current')],
        context={'default_year_type': 'current'})
    l2_line_plus1_ids = fields.One2many(
        'budget.strategic.recurrent.l2.line', 'l2_id', string="L2 Lines (+1)",
        domain=[('year_type', '=', 'plus1')],
        context={'default_year_type': 'plus1'})
    l2_line_plus2_ids = fields.One2many(
        'budget.strategic.recurrent.l2.line', 'l2_id', string="L2 Lines (+2)",
        domain=[('year_type', '=', 'plus2')],
        context={'default_year_type': 'plus2'})

    @api.constrains(
        'l2_line_ids', 'l2_line_ids.proposed_amount', 'planned_amount',
        'l2_line_plus1_ids', 'l2_line_plus1_ids.proposed_amount', 'planned_amount_plus1',
        'l2_line_plus2_ids', 'l2_line_plus2_ids.proposed_amount', 'planned_amount_plus2',
    )
    def _check_l2_proposed_total(self):
        for rec in self:
            checks = [
                (_("Current"), rec.l2_line_ids, rec.planned_amount),
                (_("Plus 1"), rec.l2_line_plus1_ids, rec.planned_amount_plus1),
                (_("Plus 2"), rec.l2_line_plus2_ids, rec.planned_amount_plus2),
            ]
            for label, lines, planned in checks:
                total = sum(lines.mapped('proposed_amount'))
                if (planned or 0.0) and total > (planned or 0.0):
                    raise ValidationError(_(
                        "%(year)s: the total proposed amount of the lines "
                        "(%(total)s) cannot exceed the Planned Amount "
                        "(%(planned)s).",
                        year=label,
                        total=f"{total:,.2f}",
                        planned=f"{planned:,.2f}"))

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        form_meta = res['views'].get('form')
        if not form_meta or not form_meta.get('arch'):
            return res
        arch_str = form_meta['arch']
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("column_invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(
                user, allowed_field, self.env['account.analytic.account'])
            # allowed_ids = allowed_values.ids
            # node.set(
            #     "domain",
            #     f"[('id','child_of',{allowed_ids}),('block_entries','=',False),"
            #     f"('own_expenditure_ceilings','=',True),"
            #     f"('tier_type_id.tier','=','1')]")

            allowed_ids = allowed_values.ids
            if allowed_ids:
                restrict = f"('id','child_of',{allowed_ids}),"
                org_restrict = ""
            else:
                restrict = ""
                org_restrict = f"('plan_id','=',{plan.id})," if field_name == 'segment1' else ""
            node.set(
                "domain",
                f"[{restrict}{org_restrict}('block_entries','=',False),"
                f"('own_expenditure_ceilings','=',True),"
                f"('tier_type_id.tier','=','1')]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res
        
    def action_load_organizations(self):
        """Button: add an L2 line for every eligible organization
        (current, +1, +2). Organizations already in the lines are skipped,
        so it is safe to click again."""
        for rec in self:
            if rec.parent_state == 'approved':
                raise UserError(_(
                    "You cannot load organizations into an approved "
                    "Strategic Ceiling."))
        self._populate_l2_lines_from_domain()
        return True
    
    def _populate_l2_lines_from_domain(self):
        Line = self.env['budget.strategic.recurrent.l2.line']
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        plan = self.env['account.analytic.plan'].search(
            [('segments', '=', 'segment1')], limit=1
        )
        if not plan or plan not in company_allowed_plans:
            return
        allowed_values = getattr(
            user, 'allowed_segment1_ids', self.env['account.analytic.account']
        )
        for rec in self:
            domain = [
                ('plan_id', '=', plan.id),
                ('block_entries', '=', False),
                ('own_expenditure_ceilings', '=', True),
                ('tier_type_id.tier', '=', '1'),
            ]
            if allowed_values:
                domain.insert(0, ('id', 'in', allowed_values.ids))
            segments = self.env['account.analytic.account'].search(domain)
            if not segments:
                continue

            existing = {
                (l.segment1.id, l.year_type)
                for l in Line.sudo().search([('l2_id', '=', rec.id)])
            }

            vals = []
            for year_type in ('current', 'plus1', 'plus2'):
                for seg in segments:
                    if (seg.id, year_type) in existing:
                        continue
                    vals.append({
                        'l2_id': rec.id,
                        'segment1': seg.id,
                        'year_type': year_type,
                    })
            if vals:
                Line.create(vals)


class BudgetStrategicRecurrentL2Line(models.Model):
    _name = 'budget.strategic.recurrent.l2.line'
    _description = 'Strategic Recurrent L2 Line'

    l2_id = fields.Many2one(
        'budget.strategic.recurrent.l2', string="Recurrent L2",
        ondelete='cascade')
    year_type = fields.Selection(
        selection=[
            ('current', 'Current'),
            ('plus1', 'Plus 1'),
            ('plus2', 'Plus 2'),
        ],
        string="Year Type", default='current', required=True)
    company_id = fields.Many2one(
        'res.company', related='l2_id.company_id', store=True, readonly=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True)
    segment1 = fields.Many2one(
        'account.analytic.account', string="Segment 1",
        domain="[('parent_id', '=', False)]")
    proposed_amount = fields.Monetary(string="Proposed Amount")