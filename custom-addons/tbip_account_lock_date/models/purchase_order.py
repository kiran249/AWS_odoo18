from odoo import _, api, models
from odoo.exceptions import ValidationError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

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

            # Purchase Order always uses Procurement lock date
            lock_field = "purchase_lock_date"
            journal_type_name = "Procurement"

            # Get Segment 1 O2M configuration
            lock_lines = analytic_account.journal_type_ids

            if not lock_lines:
                continue

            # Get only actual dates, ignore False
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
                        "You cannot add/modify purchase orders prior to "
                        "and inclusive of purchase order lock date: %(lock_date)s "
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