from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestCustomerHealth(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env.user)
        cls.salesman = cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Sally Sales",
            "login": "health_test_salesman",
            "email": "sally@example.com",
            "company_id": cls.env.company.id,
            "company_ids": [(6, 0, cls.env.company.ids)],
            "groups_id": [(6, 0, [cls.env.ref("sales_team.group_sale_salesman").id])],
        })
        cls.env["ir.config_parameter"].sudo().set_param(
            "customer_health_score.alert_on_drop", "True")

    def _customer(self, name):
        return self.env["res.partner"].create({"name": name, "is_company": True})

    def _order(self, partner, days_ago, amount=100.0):
        order = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [(0, 0, {
                "product_id": self.product_a.id,
                "product_uom_qty": 1,
                "price_unit": amount,
                "tax_id": [(5, 0, 0)],
            })],
        })
        order.action_confirm()
        order.date_order = fields.Datetime.now() - timedelta(days=days_ago)
        return order

    def _compute(self):
        self.env["res.partner"]._cron_compute_health_score()

    def test_segments(self):
        champion = self._customer("Champion")
        for days in range(5, 365, 30):   # 12 orders, the last 5 days ago
            self._order(champion, days)
        lost = self._customer("Lost")
        self._order(lost, 400)
        new = self._customer("New")
        self._order(new, 10)
        at_risk = self._customer("At Risk")
        for days in (200, 250, 300):
            self._order(at_risk, days)
        no_orders = self._customer("Prospect")

        self._compute()

        self.assertEqual(champion.health_segment, "champion")
        self.assertEqual(champion.health_order_count, 12)
        self.assertEqual(champion.health_recency_score, 5)
        self.assertEqual(lost.health_segment, "lost")
        self.assertEqual(lost.health_order_count, 0)
        self.assertEqual(new.health_segment, "new")
        self.assertEqual(at_risk.health_segment, "at_risk")
        self.assertFalse(no_orders.health_segment)
        self.assertGreater(champion.health_score, at_risk.health_score)
        self.assertGreater(at_risk.health_score, lost.health_score)
        for partner in (champion, lost, new, at_risk):
            self.assertTrue(0 <= partner.health_score <= 100)

    def test_orders_of_contacts_count_for_company(self):
        company = self._customer("Parent Co")
        contact = self.env["res.partner"].create({"name": "Buyer", "parent_id": company.id})
        self._order(contact, 3, 500)
        self._compute()
        self.assertEqual(company.health_order_count, 1)
        self.assertAlmostEqual(company.health_revenue, 500)
        self.assertFalse(contact.health_segment)

    def test_monetary_rank_and_trend(self):
        big = self._customer("Big")
        small = self._customer("Small")
        self._order(big, 20, 10000)
        self._order(big, 500, 5000)        # previous 12 months
        self._order(small, 20, 100)
        self._compute()
        self.assertEqual(big.health_monetary_score, 5)
        self.assertLess(small.health_monetary_score, big.health_monetary_score)
        self.assertAlmostEqual(big.health_trend_pct, 100.0)
        self.assertAlmostEqual(big.health_revenue_previous, 5000)

    def test_late_payer_scores_lower(self):
        punctual = self._customer("Punctual")
        late = self._customer("Late")
        for partner in (punctual, late):
            self._order(partner, 10, 1000)
        invoice = self.init_invoice(
            "out_invoice", partner=late, invoice_date=self.today - timedelta(days=70),
            amounts=[1000.0], post=False)
        invoice.invoice_date_due = self.today - timedelta(days=40)
        invoice.action_post()
        self._compute()
        self.assertEqual(late.health_payment_score, 1)
        self.assertAlmostEqual(late.health_payment_delay, 40)
        self.assertEqual(punctual.health_payment_score, 3)   # no invoices: neutral
        self.assertGreater(punctual.health_score, late.health_score)

    def test_drop_alerts_salesperson_once(self):
        customer = self._customer("Slipping")
        customer.user_id = self.salesman
        orders = [self._order(customer, days) for days in range(3, 360, 30)]
        self._compute()
        self.assertEqual(customer.health_segment, "champion")
        self.assertFalse(customer.activity_ids)

        # A year passes without orders.
        for order in orders:
            order.date_order -= timedelta(days=250)
        self._compute()
        self.assertIn(customer.health_segment, ("at_risk", "hibernating"))
        activity = customer.activity_ids
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.salesman)

        # Still bad the next night: no second activity.
        self._compute()
        self.assertEqual(len(customer.activity_ids), 1)

    def test_snapshot_once_per_day(self):
        customer = self._customer("History")
        self._order(customer, 1)
        self._compute()
        self._compute()
        snapshots = self.env["customer.health.snapshot"].search([("partner_id", "=", customer.id)])
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots.score, customer.health_score)
        self.assertEqual(customer.health_snapshot_count, 1)
        action = customer.action_view_health_history()
        self.assertEqual(action["res_model"], "customer.health.snapshot")

    def test_customer_without_orders_is_reset(self):
        customer = self._customer("Cancelled")
        order = self._order(customer, 5)
        self._compute()
        self.assertTrue(customer.health_segment)
        order._action_cancel()
        self._compute()
        self.assertFalse(customer.health_segment)
        self.assertEqual(customer.health_score, 0)
