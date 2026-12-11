from odoo import Command, _, api, fields, models

from ..services import scenario_calc as calc
from .whatif_budget import LINE_TYPES

RANK_LABELS = [("best", "Best"), ("worst", "Worst"), ("only", "Only Scenario")]


class TbipWhatifScenario(models.Model):
    _name = "tbip.whatif.scenario"
    _description = "What-If Scenario"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "budget_id, sequence, id"

    _DRIVER_FIELDS = {"growth_percent", "price_percent", "cost_percent", "budget_id"}

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer()
    budget_id = fields.Many2one(
        "tbip.whatif.budget", string="Budget Model", required=True, ondelete="cascade",
        index=True, tracking=True,
    )
    company_id = fields.Many2one(related="budget_id.company_id", store=True)
    currency_id = fields.Many2one(related="budget_id.currency_id", store=True)
    state = fields.Selection(
        [("draft", "Draft"), ("computed", "Computed")],
        default="draft", required=True, copy=False, tracking=True,
    )
    is_outdated = fields.Boolean(
        copy=False, help="The baseline changed since this scenario was last computed."
    )
    computed_date = fields.Datetime(readonly=True, copy=False)
    description = fields.Text()

    growth_percent = fields.Float(string="Volume Growth (%)", digits=(16, 2), tracking=True)
    price_percent = fields.Float(string="Selling Price (%)", digits=(16, 2), tracking=True)
    cost_percent = fields.Float(string="Input Cost (%)", digits=(16, 2), tracking=True)

    line_ids = fields.One2many("tbip.whatif.scenario.line", "scenario_id", string="Lines", copy=False)
    total_revenue = fields.Monetary(compute="_compute_totals", store=True, string="Revenue")
    total_cost = fields.Monetary(compute="_compute_totals", store=True, string="Cost")
    net_result = fields.Monetary(compute="_compute_totals", store=True, string="Net Result")

    base_revenue = fields.Monetary(related="budget_id.base_revenue")
    base_cost = fields.Monetary(related="budget_id.base_cost")
    base_net = fields.Monetary(related="budget_id.base_net")
    delta_revenue = fields.Monetary(compute="_compute_deltas", store=True, string="Δ Revenue")
    delta_cost = fields.Monetary(compute="_compute_deltas", store=True, string="Δ Cost")
    delta_net = fields.Monetary(compute="_compute_deltas", store=True, string="Δ Net")
    delta_net_percent = fields.Float(compute="_compute_deltas", store=True, string="Δ Net (%)", digits=(16, 2))

    rank_label = fields.Selection(RANK_LABELS, compute="_compute_rank_label", store=True, string="Rank")

    @api.depends("line_ids.amount", "line_ids.line_type")
    def _compute_totals(self):
        for scenario in self:
            revenue, cost, net = calc.totals(
                [{"amount": l.amount, "line_type": l.line_type} for l in scenario.line_ids]
            )
            scenario.total_revenue = revenue
            scenario.total_cost = cost
            scenario.net_result = net

    @api.depends(
        "total_revenue", "total_cost", "net_result",
        "budget_id.base_revenue", "budget_id.base_cost", "budget_id.base_net",
    )
    def _compute_deltas(self):
        for scenario in self:
            budget = scenario.budget_id
            scenario.delta_revenue = scenario.total_revenue - budget.base_revenue
            scenario.delta_cost = scenario.total_cost - budget.base_cost
            delta, percent = calc.delta_vs_base(budget.base_net, scenario.net_result)
            scenario.delta_net = delta
            scenario.delta_net_percent = percent

    @api.depends("state", "net_result", "budget_id.scenario_ids.net_result", "budget_id.scenario_ids.state")
    def _compute_rank_label(self):
        for scenario in self:
            if scenario.state != "computed" or not scenario.budget_id:
                scenario.rank_label = False
                continue
            siblings = scenario.budget_id.scenario_ids.filtered(lambda s: s.state == "computed")
            labels = calc.rank_by_net(
                [(s.id, s.net_result) for s in siblings],
                precision=scenario.currency_id.rounding or 0.005,
            )
            scenario.rank_label = labels.get(scenario.id, False)

    def write(self, vals):
        if self._DRIVER_FIELDS & set(vals) and "state" not in vals:
            vals = dict(vals, state="draft")
        return super().write(vals)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if not (default or {}).get("name"):
            for scenario, vals in zip(self, vals_list):
                vals["name"] = _("%s (copy)", scenario.name)
        return vals_list

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_apply_drivers(self):
        """Materialize scenario lines from the baseline (update / create / drop)."""
        Line = self.env["tbip.whatif.scenario.line"]
        now = fields.Datetime.now()
        for scenario in self:
            existing = {l.budget_line_id.id: l for l in scenario.line_ids if l.budget_line_id}
            commands = []
            for base in scenario.budget_id.line_ids:
                amount = calc.apply_drivers_to_line(
                    base.amount, base.line_type, base.is_variable,
                    scenario.growth_percent, scenario.price_percent, scenario.cost_percent,
                )
                vals = {
                    "sequence": base.sequence,
                    "name": base.name,
                    "line_type": base.line_type,
                    "is_variable": base.is_variable,
                    "base_amount": base.amount,
                    "amount": amount,
                }
                line = existing.pop(base.id, None)
                if line:
                    commands.append(Command.update(line.id, vals))
                else:
                    commands.append(Command.create(dict(vals, budget_line_id=base.id)))
            orphans = scenario.line_ids.filtered(lambda l: not l.budget_line_id) | Line.browse(
                [l.id for l in existing.values()]
            )
            commands += [Command.delete(l.id) for l in orphans]
            scenario.write({
                "line_ids": commands,
                "state": "computed",
                "is_outdated": False,
                "computed_date": now,
            })
        return True

    def action_reset_draft(self):
        self.write({"state": "draft"})

    def action_view_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Scenario Lines: %s", self.name),
            "res_model": "tbip.whatif.scenario.line",
            "view_mode": "list,pivot,graph",
            "domain": [("scenario_id", "=", self.id)],
        }

    def action_open_comparison(self):
        return self.budget_id[:1].action_open_comparison()


class TbipWhatifScenarioLine(models.Model):
    _name = "tbip.whatif.scenario.line"
    _description = "What-If Scenario Line"
    _order = "scenario_id, sequence, id"

    scenario_id = fields.Many2one("tbip.whatif.scenario", required=True, ondelete="cascade", index=True)
    scenario_state = fields.Selection(related="scenario_id.state", store=True, string="Scenario Status")
    budget_id = fields.Many2one(related="scenario_id.budget_id", store=True, index=True)
    company_id = fields.Many2one(related="scenario_id.company_id", store=True)
    currency_id = fields.Many2one(related="scenario_id.currency_id", store=True)
    budget_line_id = fields.Many2one("tbip.whatif.budget.line", string="Baseline Line", ondelete="set null")
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Label", required=True)
    line_type = fields.Selection(LINE_TYPES, string="Type", required=True)
    is_variable = fields.Boolean(string="Variable")
    base_amount = fields.Monetary(string="Base Amount")
    amount = fields.Monetary(string="Scenario Amount")
    delta_amount = fields.Monetary(compute="_compute_amounts", store=True, string="Δ Amount")
    signed_amount = fields.Monetary(
        compute="_compute_amounts", store=True, string="Net Contribution",
        help="Revenue counted positive, cost counted negative.",
    )

    @api.depends("amount", "base_amount", "line_type")
    def _compute_amounts(self):
        for line in self:
            line.delta_amount = line.amount - line.base_amount
            line.signed_amount = line.amount if line.line_type == "revenue" else -line.amount
