from odoo import api, fields, models, _
from odoo.exceptions import UserError
from lxml import etree
import json

class StrategicCapitalExpCeiling(models.Model):
    _name = 'strategic.capital.exp.ceiling'
    _description = 'Strategic Capital Expenditure Ceiling'
    _inherit = ['mail.thread']
    name = fields.Char(string="Reference", default=lambda self: _('New'), copy=False, readonly=True)
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string="Budget Year",
        required=True
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Segment 1",
        domain="[('parent_id', '=', False)]"
    )
    ceiling_type = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
        required=True,
        readonly=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string="Status",
        default='draft',
        tracking=True,
    )

    planned_amount_current = fields.Monetary(
        string="Planned Amount",
        currency_field='currency_id',
        readonly=True
    )
    planned_amount_plus1 = fields.Monetary(
        string="Projected Amount FY1",
        currency_field='currency_id',
        readonly=True
    )
    planned_amount_plus2 = fields.Monetary(
        string="Projected Amount FY2",
        currency_field='currency_id',
        readonly=True
    )
    reserve_amount_current = fields.Monetary(
        string="Reserve Amount",
        currency_field='currency_id'
    )
    reserve_amount_plus1 = fields.Monetary(
        string="Reserve Amount FY1",
        currency_field='currency_id'
    )
    reserve_amount_plus2 = fields.Monetary(
        string="Reserve Amount FY2",
        currency_field='currency_id'
    ) 

    target_line_ids = fields.One2many(
        'strategic.capital.exp.ceiling.line',
        'target_id',
        string="Capital Expenditure Ceiling"
    )
    target_groups_json = fields.Char(compute='_compute_target_groups_json', store=False)

    planned_amount_current_label = fields.Char(compute='_compute_amount_labels')
    planned_amount_plus1_label = fields.Char(compute='_compute_amount_labels')
    planned_amount_plus2_label = fields.Char(compute='_compute_amount_labels')
    reserve_amount_current_label = fields.Char(compute='_compute_amount_labels')
    reserve_amount_plus1_label = fields.Char(compute='_compute_amount_labels')
    reserve_amount_plus2_label = fields.Char(compute='_compute_amount_labels')

    @api.depends('fiscal_year_id')
    def _compute_amount_labels(self):
        for rec in self:
            if rec.fiscal_year_id and rec.fiscal_year_id.date_from:
                year = rec.fiscal_year_id.date_from.year
                rec.planned_amount_current_label = f"{year} - Planned Amount"
                rec.planned_amount_plus1_label = f"{year + 1} - Projected Amount"
                rec.planned_amount_plus2_label = f"{year + 2} - Projected Amount"
                rec.reserve_amount_current_label = f"{year} - Reserve Amount"
                rec.reserve_amount_plus1_label = f"{year + 1} - Reserve Amount"
                rec.reserve_amount_plus2_label = f"{year + 2} - Reserve Amount"
            else:
                rec.planned_amount_current_label = "Planned Amount"
                rec.planned_amount_plus1_label = "Projected Amount"
                rec.planned_amount_plus2_label = "Projected Amount"
                rec.reserve_amount_current_label = "Reserve Amount"
                rec.reserve_amount_plus1_label = "Reserve Amount"
                rec.reserve_amount_plus2_label = "Reserve Amount"

    @api.depends('fiscal_year_id')
    def _compute_target_groups_json(self):
        for rec in self:
            fy = rec.fiscal_year_id
            year = None
            if fy:
                year = fy.date_from.year if fy.date_from else (fy.date_to.year if fy.date_to else None)
            if year:
                label_cur = str(year)
                label_p1 = str(year + 1)
                label_p2 = str(year + 2)
            else:
                label_cur, label_p1, label_p2 = _("Current"), _("+1"), _("+2")
            rec.target_groups_json = json.dumps([
                {
                    "label": label_cur,
                    "columns": [
                        "proposed_amount",
                        "current_central_amt",
                        "current_local_amt"
                    ]
                },
                {
                    "label": label_p1,
                    "columns": [
                        "proposed_amount_plus1",
                        "current_central_amt_plus1",
                        "current_local_amt_plus1"
                    ]
                },
                {
                    "label": label_p2,
                    "columns": [
                        "proposed_amount_plus2",
                        "current_central_amt_plus2",
                        "current_local_amt_plus2"
                    ]
                },
            ])


    @api.onchange(
        'reserve_amount_current',
        'reserve_amount_plus1',
        'reserve_amount_plus2'
    )
    def _onchange_reserve_amount(self):
        for rec in self:
            for line in rec.target_line_ids:
                if rec.reserve_amount_current != rec._origin.reserve_amount_current:
                    line.proposed_amount = (
                        rec.planned_amount_current - rec.reserve_amount_current
                    )
                    line.current_central_amt = 0.0
                    line.current_local_amt = 0.0
                if rec.reserve_amount_plus1 != rec._origin.reserve_amount_plus1:
                    line.proposed_amount_plus1 = (
                        rec.planned_amount_plus1 - rec.reserve_amount_plus1
                    )
                    line.current_central_amt_plus1 = 0.0
                    line.current_local_amt_plus1 = 0.0
                if rec.reserve_amount_plus2 != rec._origin.reserve_amount_plus2:
                    line.proposed_amount_plus2 = (
                        rec.planned_amount_plus2 - rec.reserve_amount_plus2
                    )
                    line.current_central_amt_plus2 = 0.0
                    line.current_local_amt_plus2 = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'strategic.capital.exp.ceiling'
                ) or _('New')
        return super().create(vals_list)

    def action_fetch_from_strategic_capital_exp_ceiling(self):
        self.ensure_one()
        if not self.ceiling_type:
            raise UserError(_("Please select a Ceiling Type before fetching."))
        if self.ceiling_type.type != 'capital_expenditure':
            raise UserError(_("This fetch is only applicable for Capital Expenditure."))
        if not self.segment1:
            raise UserError(_("Please select an Organization before fetching."))
        ceiling = self.env['budget.strategic.ceiling'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
        ], limit=1)
        if not ceiling:
            raise UserError(_("No Strategic Ceiling found for the selected Budget Year."))
        expenditure_line = ceiling.strategic_ceiling_expenditure_ids.filtered(
            lambda line: line.budget_ceiling_type_id
            and line.budget_ceiling_type_id.type == 'capital_expenditure'
        )
        if not expenditure_line:
            raise UserError(_(
                "No Capital Expenditure expenditure line found "
                "for the selected Budget Year."
            ))
        expenditure_line = expenditure_line[0]
        self.planned_amount_current = expenditure_line.planned_amount
        self.planned_amount_plus1 = expenditure_line.plus_1_projected_amount
        self.planned_amount_plus2 = expenditure_line.plus_2_projected_amount
        vals = {
            'segment1': self.segment1.id,
            'proposed_amount': self.planned_amount_current - self.reserve_amount_current,
            'proposed_amount_plus1': self.planned_amount_plus1 - self.reserve_amount_plus1,
            'proposed_amount_plus2': self.planned_amount_plus2 - self.reserve_amount_plus2,
        }
        existing_line = self.target_line_ids[:1]
        if existing_line:
            existing_line.write(vals)
        else:
            vals['target_id'] = self.id
            self.env['strategic.capital.exp.ceiling.line'].create(vals)
        return True

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta or not view_meta.get('arch'):
                continue
            arch_str = view_meta['arch']
            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue
            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )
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
                    user,
                    allowed_field,
                    self.env['account.analytic.account']
                )

                allowed_ids = allowed_values.ids
                if allowed_ids:
                    node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
                else:
                    node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
                    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

class StrategicCapitalExpCeilingLine(models.Model):
    _name = 'strategic.capital.exp.ceiling.line'
    _description = 'Strategic Capital Expenditure Ceiling Line'
    target_id = fields.Many2one(
        'strategic.capital.exp.ceiling',
        string="Capital Expenditure Ceiling",
        ondelete='cascade'
    )
    company_id = fields.Many2one(
        'res.company',
        related='target_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Segment 1",
        domain="[('parent_id', '=', False)]"
    )
    proposed_amount = fields.Monetary(string="Proposed Amount")
    current_central_amt = fields.Monetary(string="Central")
    current_local_amt = fields.Monetary(string="Local")
    proposed_amount_plus1 = fields.Monetary(string="Proposed Amount")
    current_central_amt_plus1 = fields.Monetary(string="Central")
    current_local_amt_plus1 = fields.Monetary(string="Local")
    proposed_amount_plus2 = fields.Monetary(string="Proposed Amount")
    current_central_amt_plus2 = fields.Monetary(string="Central")
    current_local_amt_plus2 = fields.Monetary(string="Local")
    @api.constrains(
        'proposed_amount',
        'current_central_amt',
        'current_local_amt',
        'proposed_amount_plus1',
        'current_central_amt_plus1',
        'current_local_amt_plus1',
        'proposed_amount_plus2',
        'current_central_amt_plus2',
        'current_local_amt_plus2',
    )
    def _check_amount_split(self):
        for line in self:
            if line.current_central_amt + line.current_local_amt > line.proposed_amount:
                raise UserError(_(
                    "Central + Local amount cannot exceed the Proposed Amount for the current year."
                ))
            if line.current_central_amt_plus1 + line.current_local_amt_plus1 > line.proposed_amount_plus1:
                raise UserError(_(
                    "Central + Local amount cannot exceed the Proposed Amount for Plus 1 year."
                ))
            if line.current_central_amt_plus2 + line.current_local_amt_plus2 > line.proposed_amount_plus2:
                raise UserError(_(
                    "Central + Local amount cannot exceed the Proposed Amount for Plus 2 year."
                ))