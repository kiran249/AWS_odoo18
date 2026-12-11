from odoo import _, api, models
from odoo.exceptions import ValidationError


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def _check_hard_lock(self):
        for payment in self:
            payment.company_id._check_hard_lock_to_date(
                [payment.date]
            )

    def _check_segment1_lock_date(self):
        for payment in self:
            if not payment.date:
                continue

            analytic_account = payment.segment1

            if not analytic_account:
                continue

            # Inbound payment → Revenue
            if payment.payment_type == "inbound":
                lock_field = "sale_lock_date"
                journal_type_name = "Revenue"

            # Outbound payment → Procurement
            elif payment.payment_type == "outbound":
                lock_field = "purchase_lock_date"
                journal_type_name = "Procurement"

            else:
                continue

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

            # There should normally be one configured date.
            # max() also safely handles multiple lines.
            lock_date = max(lock_dates)

            if payment.date <= lock_date:
                raise ValidationError(
                    _(
                        "You cannot add/modify payments prior to "
                        "and inclusive of payment lock date: %(lock_date)s "
                        "for %(journal_type)s payments "
                        "for this organization: %(analytic_account)s.",
                        lock_date=lock_date,
                        journal_type=journal_type_name,
                        analytic_account=analytic_account.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)

        payments._check_hard_lock()
        payments._check_segment1_lock_date()

        return payments

    def write(self, vals):
        result = super().write(vals)

        self._check_hard_lock()
        self._check_segment1_lock_date()

        return result

    def unlink(self):
        self._check_hard_lock()
        self._check_segment1_lock_date()

        return super().unlink()