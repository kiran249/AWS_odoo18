from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCreditControl(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            "account_use_credit_limit": True,
            "credit_block_overdue": True,
            "credit_include_open_orders": True,
        })
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.salesman = Users.create({
            "name": "Sam Sales",
            "login": "credit_test_salesman",
            "email": "sam@example.com",
            "company_id": cls.company.id,
            "company_ids": [(6, 0, cls.company.ids)],
            "groups_id": [(6, 0, [cls.env.ref("sales_team.group_sale_salesman").id])],
        })
        cls.manager = Users.create({
            "name": "Carla Credit",
            "login": "credit_test_manager",
            "email": "carla@example.com",
            "company_id": cls.company.id,
            "company_ids": [(6, 0, cls.company.ids)],
            "groups_id": [(6, 0, [cls.env.ref("sale_credit_control.group_credit_manager").id])],
        })
        cls.partner = cls.env["res.partner"].create({"name": "Credit Customer", "is_company": True})
        cls.partner.credit_limit = 1000.0
        cls.product = cls.env["product.product"].create({
            "name": "Widget", "list_price": 100.0, "taxes_id": [(5, 0, 0)],
        })

    def _order(self, price):
        return self.env["sale.order"].with_user(self.salesman).create({
            "partner_id": self.partner.id,
            "order_line": [(0, 0, {
                "product_id": self.product.id,
                "product_uom_qty": 1,
                "price_unit": price,
            })],
        })

    def test_within_limit_confirms(self):
        order = self._order(500)
        self.assertEqual(order.credit_check_state, "ok")
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_near_limit_warns(self):
        order = self._order(900)
        self.assertEqual(order.credit_check_state, "warning")

    def test_over_limit_blocked(self):
        order = self._order(1500)
        self.assertEqual(order.credit_check_state, "blocked")
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_open_orders_count_in_exposure(self):
        self._order(600).action_confirm()
        second = self._order(600)
        with self.assertRaises(UserError):
            second.action_confirm()

    def test_salesman_cannot_approve(self):
        order = self._order(1500)
        with self.assertRaises(AccessError):
            order.action_credit_approve()

    def test_approval_flow(self):
        order = self._order(1500)
        order.action_credit_request_approval()
        self.assertTrue(order.credit_approval_requested)
        self.assertTrue(order.activity_ids.filtered(lambda a: a.user_id == self.manager))

        order.with_user(self.manager).action_credit_approve()
        self.assertEqual(order.credit_check_state, "approved")
        self.assertFalse(order.activity_ids.filtered(lambda a: a.user_id == self.manager))

        # Raising the amount above the approved one invalidates the approval
        order.order_line.price_unit = 2000
        self.assertEqual(order.credit_check_state, "blocked")
        order.order_line.price_unit = 1500
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_credit_hold_blocks_everything(self):
        self.partner.with_user(self.manager).write({
            "credit_hold": True, "credit_hold_reason": "Disputed payment"})
        order = self._order(10)
        self.assertEqual(order.credit_check_state, "blocked")
        self.assertIn("Disputed payment", order.credit_check_message)
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_salesman_cannot_set_hold(self):
        with self.assertRaises(AccessError):
            self.partner.with_user(self.salesman).write({"credit_hold": True})

    def test_no_limit_when_feature_disabled(self):
        self.company.account_use_credit_limit = False
        order = self._order(50000)
        self.assertEqual(order.credit_check_state, "ok")
        order.action_confirm()
        self.assertEqual(order.state, "sale")
