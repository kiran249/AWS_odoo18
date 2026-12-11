from odoo import _, api, models
from odoo.exceptions import ValidationError


class PaymentOrder(models.Model):
    _inherit = "payment.order"

    def _check_hard_lock(self):
        for order in self:
            if not order.date:
                continue

            order.company_id._check_hard_lock_to_date(
                [order.date]
            )

    def _check_segment1_lock_date(self):
        for order in self:
            if not order.date:
                
                continue

            # Get Segment 1 / Organization
            analytic_account = order.segment1

            if not analytic_account:
                
                continue

            # Determine journal type from treasury bank
            if not order.treasury_bank_id:
                
                continue

            journal_type = order.treasury_bank_id.type

            journal_type_map = {
                "bank": ("bank_lock_date", "Bank"),
                "cash": ("cash_lock_date", "Cash"),
                "credit": ("credit_lock_date", "Credit"),
                "general": ("general_lock_date", "Miscellaneous"),
            }

            if journal_type not in journal_type_map:
                
                continue

            lock_field, journal_type_name = journal_type_map[journal_type]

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

            # Check payment order date
            if order.date <= lock_date:
                raise ValidationError(
                    _(
                        "You cannot add/modify payment orders prior to "
                        "and inclusive of payment order lock date: %(lock_date)s "
                        "for %(journal_type)s for this organization: "
                        "%(analytic_account)s.",
                        lock_date=lock_date,
                        journal_type=journal_type_name,
                        analytic_account=analytic_account.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("payment.order")
                    or "New"
                )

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