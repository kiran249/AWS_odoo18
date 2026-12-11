from odoo import Command
from odoo.tests import TransactionCase, tagged

from ..services import scenario_calc as calc


@tagged("post_install", "-at_install")
class TestWhatifBudget(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.budget = cls.env["tbip.whatif.budget"].create({
            "name": "Test Budget",
            "line_ids": [
                Command.create({"name": "Sales", "line_type": "revenue", "is_variable": True, "amount": 1000.0}),
                Command.create({"name": "Materials", "line_type": "cost", "is_variable": True, "amount": 600.0}),
                Command.create({"name": "Rent", "line_type": "cost", "is_variable": False, "amount": 300.0}),
            ],
        })

    def _scenario(self, name, growth=0.0, price=0.0, cost=0.0):
        return self.env["tbip.whatif.scenario"].create({
            "name": name, "budget_id": self.budget.id,
            "growth_percent": growth, "price_percent": price, "cost_percent": cost,
        })

    def test_calc_service(self):
        self.assertAlmostEqual(calc.apply_drivers_to_line(100, "revenue", True, 10, 5, 50), 115.5)
        self.assertAlmostEqual(calc.apply_drivers_to_line(100, "cost", False, 10, 5, 20), 120.0)
        self.assertEqual(calc.rank_by_net([(1, 10.0)]), {1: "only"})
        self.assertEqual(calc.rank_by_net([(1, 10.0), (2, 5.0), (3, 7.0)]), {1: "best", 2: "worst", 3: False})
        self.assertEqual(calc.driver_values(-10, 10, 5), [-10, -5, 0, 5, 10])

    def test_baseline_totals(self):
        self.assertAlmostEqual(self.budget.base_revenue, 1000.0)
        self.assertAlmostEqual(self.budget.base_cost, 900.0)
        self.assertAlmostEqual(self.budget.base_net, 100.0)

    def test_apply_drivers(self):
        scenario = self._scenario("Growth", growth=10.0, price=5.0)
        scenario.action_apply_drivers()
        self.assertEqual(scenario.state, "computed")
        self.assertEqual(len(scenario.line_ids), 3)
        self.assertAlmostEqual(scenario.total_revenue, 1155.0)
        self.assertAlmostEqual(scenario.total_cost, 960.0)
        self.assertAlmostEqual(scenario.net_result, 195.0)
        self.assertAlmostEqual(scenario.delta_net, 95.0)
        self.assertAlmostEqual(scenario.delta_net_percent, 95.0)
        self.assertEqual(scenario.rank_label, "only")

    def test_ranking(self):
        good = self._scenario("Good", price=10.0)
        bad = self._scenario("Bad", cost=10.0)
        mid = self._scenario("Mid")
        (good | bad | mid).action_apply_drivers()
        self.assertEqual(good.rank_label, "best")
        self.assertEqual(bad.rank_label, "worst")
        self.assertFalse(mid.rank_label)
        self.assertEqual(self.budget.best_scenario_id, good)

    def test_driver_change_resets_state(self):
        scenario = self._scenario("S")
        scenario.action_apply_drivers()
        scenario.growth_percent = 5.0
        self.assertEqual(scenario.state, "draft")

    def test_sync_lines(self):
        scenario = self._scenario("Sync", growth=10.0)
        scenario.action_apply_drivers()
        self.budget.line_ids.filtered(lambda l: l.name == "Rent").unlink()
        self.assertTrue(scenario.is_outdated)
        self.budget.line_ids = [Command.create({"name": "Services", "line_type": "revenue", "amount": 50.0})]
        scenario.action_apply_drivers()
        self.assertFalse(scenario.is_outdated)
        self.assertEqual(sorted(scenario.line_ids.mapped("name")), ["Materials", "Sales", "Services"])

    def test_sensitivity(self):
        analysis = self.env["tbip.whatif.sensitivity"].create({
            "name": "Cost sweep", "budget_id": self.budget.id, "driver": "cost",
            "range_min_percent": -10.0, "range_max_percent": 20.0, "step_percent": 5.0,
        })
        analysis.action_run()
        self.assertEqual(len(analysis.line_ids), 7)
        # net(c) = 1000 - 900 * (1 + c/100) = 100 - 9c
        self.assertAlmostEqual(analysis.base_net, 100.0)
        self.assertAlmostEqual(analysis.best_driver_value, -10.0)
        self.assertAlmostEqual(analysis.best_net, 190.0)
        self.assertAlmostEqual(analysis.worst_driver_value, 20.0)
        self.assertAlmostEqual(analysis.worst_net, -80.0)
        self.assertTrue(analysis.has_break_even)
        self.assertAlmostEqual(analysis.break_even_value, 100.0 / 9.0, places=4)
        self.assertTrue(analysis.break_even_in_range)
        self.assertTrue(analysis.chart_svg)
        action = analysis.line_ids.filtered("is_worst").action_create_scenario()
        scenario = self.env["tbip.whatif.scenario"].browse(action["res_id"])
        self.assertAlmostEqual(scenario.net_result, -80.0)

    def test_generic_source_any_model(self):
        """A source on res.partner, summing `color` grouped by `type`."""
        partners = self.env["res.partner"].create([
            {"name": "A", "type": "contact", "color": 3},
            {"name": "B", "type": "contact", "color": 4},
            {"name": "C", "type": "invoice", "color": 5},
        ])
        fields_model = self.env["ir.model.fields"]
        source = self.env["tbip.whatif.source"].create({
            "name": "Partners",
            "model_id": self.env["ir.model"]._get("res.partner").id,
            "amount_field_id": fields_model._get("res.partner", "color").id,
            "group_field_id": fields_model._get("res.partner", "type").id,
            "line_type_mode": "revenue",
        })
        wizard = self.env["tbip.whatif.load.wizard"].with_context(
            active_model="res.partner", active_ids=partners.ids
        ).create({"source_id": source.id, "budget_name": "From partners"})
        action = wizard.action_load()
        budget = self.env["tbip.whatif.budget"].browse(action["res_id"])
        amounts = {l.source_key: l.amount for l in budget.line_ids}
        self.assertEqual(amounts, {"contact": 7.0, "invoice": 5.0})
        self.assertAlmostEqual(budget.base_revenue, 12.0)
        source.action_add_contextual_action()
        self.assertEqual(source.action_id.binding_model_id.model, "res.partner")
