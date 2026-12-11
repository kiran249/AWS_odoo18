from odoo import _, api, models
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _check_hard_lock(self):
        for order in self:
            if not order.date_order:
                continue

            order.company_id._check_hard_lock_to_date(
                [order.date_order.date()]
            )

    def _check_segment1_lock_date(self):
        for order in self:
            if not order.date_order:
                continue

            # Get Segment 1 / Organization
            analytic_account = order.segment1

            if not analytic_account:
                continue

            # Sale Order uses Revenue lock date
            lock_field = "sale_lock_date"
            journal_type_name = "Revenue"

            # Get Segment 1 O2M configuration
            lock_lines = analytic_account.journal_type_ids

            if not lock_lines:
                continue

            # Ignore empty dates
            lock_dates = [
                date
                for date in lock_lines.mapped(lock_field)
                if date
            ]

            if not lock_dates:
                continue

            lock_date = max(lock_dates)

            order_date = order.date_order.date()

            if order_date <= lock_date:
                raise ValidationError(
                    _(
                        "You cannot add/modify sales orders prior to "
                        "and inclusive of sales order lock date: %(lock_date)s "
                        "for %(journal_type)s for this organization: "
                        "%(analytic_account)s.",
                        lock_date=lock_date,
                        journal_type=journal_type_name,
                        analytic_account=analytic_account.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)

        orders._check_hard_lock()
        orders._check_segment1_lock_date()

        return orders

    def write(self, vals):
        result = super().write(vals)

        self._check_hard_lock()
        self._check_segment1_lock_date()

        return result

    def unlink(self):
        self._check_hard_lock()
        self._check_segment1_lock_date()

        return super().unlink()