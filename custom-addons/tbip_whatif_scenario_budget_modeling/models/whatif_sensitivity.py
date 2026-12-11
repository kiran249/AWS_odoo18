from markupsafe import Markup, escape

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services import scenario_calc as calc

DRIVERS = [("growth", "Volume Growth"), ("price", "Selling Price"), ("cost", "Input Cost")]
MAX_STEPS = 500


class TbipWhatifSensitivity(models.Model):
    _name = "tbip.whatif.sensitivity"
    _description = "What-If Sensitivity Analysis"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(required=True, tracking=True)
    budget_id = fields.Many2one(
        "tbip.whatif.budget", string="Budget Model", required=True, ondelete="cascade", tracking=True
    )
    company_id = fields.Many2one(related="budget_id.company_id", store=True)
    currency_id = fields.Many2one(related="budget_id.currency_id", store=True)
    scenario_id = fields.Many2one(
        "tbip.whatif.scenario",
        string="Start From Scenario",
        domain="[('budget_id', '=', budget_id)]",
        help="Copies the scenario assumptions as the fixed base point.",
    )
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done")], default="draft", required=True, copy=False, tracking=True
    )
    driver = fields.Selection(DRIVERS, required=True, default="cost", tracking=True)
    growth_percent = fields.Float(string="Volume Growth (%)", digits=(16, 2))
    price_percent = fields.Float(string="Selling Price (%)", digits=(16, 2))
    cost_percent = fields.Float(string="Input Cost (%)", digits=(16, 2))
    range_min_percent = fields.Float(string="Range From (%)", default=-20.0, digits=(16, 2))
    range_max_percent = fields.Float(string="Range To (%)", default=20.0, digits=(16, 2))
    step_percent = fields.Float(string="Step (%)", default=5.0, digits=(16, 2))

    line_ids = fields.One2many("tbip.whatif.sensitivity.line", "analysis_id", string="Results", copy=False)
    base_net = fields.Monetary(string="Net at Base Point", readonly=True, copy=False)
    best_driver_value = fields.Float(string="Best Driver Value (%)", readonly=True, copy=False, digits=(16, 2))
    best_net = fields.Monetary(string="Best Net Result", readonly=True, copy=False)
    worst_driver_value = fields.Float(string="Worst Driver Value (%)", readonly=True, copy=False, digits=(16, 2))
    worst_net = fields.Monetary(string="Worst Net Result", readonly=True, copy=False)
    has_break_even = fields.Boolean(readonly=True, copy=False)
    break_even_value = fields.Float(
        string="Break-even Driver Value (%)", readonly=True, copy=False, digits=(16, 4),
        help="Exact driver value at which the net result is zero, the other drivers staying fixed.",
    )
    break_even_in_range = fields.Boolean(readonly=True, copy=False)
    run_date = fields.Datetime(readonly=True, copy=False)
    chart_svg = fields.Html(compute="_compute_chart_svg", sanitize=False, string="Chart")

    @api.constrains("range_min_percent", "range_max_percent", "step_percent")
    def _check_range(self):
        for analysis in self:
            try:
                calc.driver_values(
                    analysis.range_min_percent, analysis.range_max_percent,
                    analysis.step_percent, max_steps=MAX_STEPS,
                )
            except ValueError as err:
                raise ValidationError(str(err)) from err

    @api.onchange("scenario_id")
    def _onchange_scenario_id(self):
        if self.scenario_id:
            self.growth_percent = self.scenario_id.growth_percent
            self.price_percent = self.scenario_id.price_percent
            self.cost_percent = self.scenario_id.cost_percent

    @api.onchange("budget_id")
    def _onchange_budget_id(self):
        if self.scenario_id and self.scenario_id.budget_id != self.budget_id:
            self.scenario_id = False

    def _fixed_assumptions(self):
        return {"growth": self.growth_percent, "price": self.price_percent, "cost": self.cost_percent}

    def action_run(self):
        for analysis in self:
            if not analysis.budget_id.line_ids:
                raise UserError(_("The budget model %s has no baseline lines.", analysis.budget_id.name))
            try:
                table = calc.sensitivity_table(
                    analysis.budget_id._get_base_lines(),
                    analysis.driver,
                    analysis._fixed_assumptions(),
                    analysis.range_min_percent,
                    analysis.range_max_percent,
                    analysis.step_percent,
                    max_steps=MAX_STEPS,
                )
            except ValueError as err:
                raise UserError(str(err)) from err
            best, worst = table["best"], table["worst"]
            commands = [Command.clear()]
            for seq, row in enumerate(table["rows"], start=1):
                commands.append(Command.create({
                    "sequence": seq,
                    "driver_value": row["driver_value"],
                    "revenue": row["revenue"],
                    "cost": row["cost"],
                    "net_result": row["net_result"],
                    "delta_net": row["delta_net"],
                    "is_base": row["is_base"],
                    "is_best": row is best,
                    "is_worst": row is worst and worst is not best,
                }))
            break_even = table["break_even"]
            analysis.write({
                "line_ids": commands,
                "state": "done",
                "run_date": fields.Datetime.now(),
                "base_net": table["base_net"],
                "best_driver_value": best["driver_value"],
                "best_net": best["net_result"],
                "worst_driver_value": worst["driver_value"],
                "worst_net": worst["net_result"],
                "has_break_even": break_even is not None,
                "break_even_value": break_even or 0.0,
                "break_even_in_range": break_even is not None
                and analysis.range_min_percent <= break_even <= analysis.range_max_percent,
            })
        return True

    def action_reset_draft(self):
        self.write({"state": "draft", "line_ids": [Command.clear()]})

    # ------------------------------------------------------------------
    # Inline SVG chart (no JS asset needed)
    # ------------------------------------------------------------------
    @api.depends("line_ids.net_result", "line_ids.driver_value", "break_even_value", "has_break_even")
    def _compute_chart_svg(self):
        for analysis in self:
            analysis.chart_svg = analysis._render_chart()

    def _render_chart(self):
        lines = self.line_ids.sorted("driver_value")
        if len(lines) < 2:
            return False
        width, height, pad_l, pad_r, pad_t, pad_b = 640, 240, 70, 20, 20, 40
        xs = lines.mapped("driver_value")
        ys = lines.mapped("net_result") + [0.0]
        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)
        if y_max == y_min:
            y_max += 1.0
        x_span = (x_max - x_min) or 1.0
        y_span = y_max - y_min

        def px(x):
            return pad_l + (x - x_min) / x_span * (width - pad_l - pad_r)

        def py(y):
            return pad_t + (y_max - y) / y_span * (height - pad_t - pad_b)

        points = " ".join("%.1f,%.1f" % (px(l.driver_value), py(l.net_result)) for l in lines)
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
            'style="width:100%%;max-width:720px;font-family:sans-serif;font-size:11px">' % (width, height),
            '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#999" stroke-dasharray="4 3"/>'
            % (pad_l, py(0), width - pad_r, py(0)),
            '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#ccc"/>' % (pad_l, pad_t, pad_l, height - pad_b),
            '<polyline fill="none" stroke="#3b6fb6" stroke-width="2.5" points="%s"/>' % points,
        ]
        for line in lines:
            color = "#2e9d5b" if line.is_best else "#d64545" if line.is_worst else "#3b6fb6"
            radius = 5 if (line.is_best or line.is_worst or line.is_base) else 3
            stroke = ' stroke="#222" stroke-width="1.5"' if line.is_base else ""
            parts.append('<circle cx="%.1f" cy="%.1f" r="%d" fill="%s"%s/>'
                         % (px(line.driver_value), py(line.net_result), radius, color, stroke))
        if self.has_break_even and x_min <= self.break_even_value <= x_max:
            bx = px(self.break_even_value)
            parts.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#e08a00" stroke-dasharray="5 3"/>'
                         % (bx, pad_t, bx, height - pad_b))
            parts.append('<text x="%.1f" y="%d" fill="#e08a00" text-anchor="middle">%s %.2f%%</text>'
                         % (bx, pad_t - 6 if pad_t > 12 else 12, escape(_("Break-even")), self.break_even_value))
        for value, anchor in ((x_min, "start"), (x_max, "end")):
            parts.append('<text x="%.1f" y="%d" text-anchor="%s" fill="#555">%+.2f%%</text>'
                         % (px(value), height - pad_b + 16, anchor, value))
        for value in (y_max, 0.0, y_min):
            parts.append('<text x="%d" y="%.1f" text-anchor="end" fill="#555">%s</text>'
                         % (pad_l - 6, py(value) + 4, "{:,.0f}".format(value)))
        driver_label = dict(DRIVERS).get(self.driver, "")
        parts.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#333">%s (%%)</text>'
                     % ((pad_l + width - pad_r) / 2, height - 4, escape(driver_label)))
        parts.append("</svg>")
        return Markup("".join(parts))


class TbipWhatifSensitivityLine(models.Model):
    _name = "tbip.whatif.sensitivity.line"
    _description = "What-If Sensitivity Result"
    _order = "analysis_id, sequence, id"

    analysis_id = fields.Many2one("tbip.whatif.sensitivity", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="analysis_id.company_id", store=True)
    currency_id = fields.Many2one(related="analysis_id.currency_id", store=True)
    sequence = fields.Integer()
    driver_value = fields.Float(string="Driver Value (%)", digits=(16, 2))
    revenue = fields.Monetary()
    cost = fields.Monetary()
    net_result = fields.Monetary(string="Net Result")
    delta_net = fields.Monetary(string="Δ Net vs Base")
    is_base = fields.Boolean(string="Base")
    is_best = fields.Boolean(string="Best")
    is_worst = fields.Boolean(string="Worst")

    def action_create_scenario(self):
        """Turn one step of the sweep into a real scenario."""
        self.ensure_one()
        analysis = self.analysis_id
        vals = {
            "growth_percent": analysis.growth_percent,
            "price_percent": analysis.price_percent,
            "cost_percent": analysis.cost_percent,
        }
        vals["%s_percent" % analysis.driver] = self.driver_value
        driver_label = dict(analysis._fields["driver"]._description_selection(self.env))[analysis.driver]
        scenario = self.env["tbip.whatif.scenario"].create(dict(
            vals,
            budget_id=analysis.budget_id.id,
            name=_("%(analysis)s – %(driver)s %(value)s",
                   analysis=analysis.name, driver=driver_label, value="%+.2f%%" % self.driver_value),
        ))
        scenario.action_apply_drivers()
        return {
            "type": "ir.actions.act_window",
            "res_model": "tbip.whatif.scenario",
            "res_id": scenario.id,
            "view_mode": "form",
        }
