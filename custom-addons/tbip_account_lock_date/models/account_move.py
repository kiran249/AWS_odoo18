from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.addons.account.models.account_move import BYPASS_LOCK_CHECK


class AccountMove(models.Model):
    _inherit = "account.move"

    def _check_hard_lock(self):
        

        for move in self:
            dates = [
                move.date,
                move.invoice_date,
                move.invoice_date_due,
            ]

            move.company_id._check_hard_lock_to_date(dates)

    # def _check_journal_type_lock(self):
        

    #     for move in self:
    #         if move.move_type in (
    #             "out_invoice",
    #             "out_refund",
    #             "out_receipt",
    #         ):
    #             journal_type = "sale"

    #         elif move.move_type in (
    #             "in_invoice",
    #             "in_refund",
    #             "in_receipt",
    #         ):
    #             journal_type = "purchase"

    #         elif move.move_type == "entry":
    #             journal_type = move.journal_id.type

    #         else:
    #             continue

    #         move.company_id._check_journal_type_lock_to_date(
    #             journal_type,
    #             [
    #                 move.date,
    #                 move.invoice_date,
    #                 move.invoice_date_due,
    #             ],
    #         )

    def _check_segment1_lock_date(self):
        for move in self:
            if not move.date:
                continue

            analytic_account = move.segment1

            if not analytic_account:
                continue

            # Determine journal type
            if move.move_type in (
                "out_invoice",
                "out_refund",
                "out_receipt",
            ):
                lock_field = "sale_lock_date"
                journal_type_name = "Revenue"

            elif move.move_type in (
                "in_invoice",
                "in_refund",
                "in_receipt",
            ):
                lock_field = "purchase_lock_date"
                journal_type_name = "Procurement"

            elif move.move_type == "entry":
                journal_type = move.journal_id.type

                journal_type_map = {
                    "bank": ("bank_lock_date", "Bank"),
                    "cash": ("cash_lock_date", "Cash"),
                    "credit": ("credit_lock_date", "Credit"),
                    "general": ("general_lock_date", "Miscellaneous"),
                }

                if journal_type not in journal_type_map:
                    continue

                lock_field, journal_type_name = journal_type_map[journal_type]

            else:
                continue

            # Get the lock configuration from Segment 1 O2M
            lock_lines = analytic_account.journal_type_ids

            if not lock_lines:
                continue

            # Get the configured lock date
            lock_date = max(
                lock_lines.mapped(lock_field)
            ) if lock_lines.mapped(lock_field) else False

            if not lock_date:
                continue

            # Check all relevant dates
            dates = [
                move.date,
                move.invoice_date,
                move.invoice_date_due,
            ]

            dates = [date for date in dates if date]

            if any(date <= lock_date for date in dates):
                raise ValidationError(
                    _(
                        "You cannot add/modify entries prior to "
                        "and inclusive of entries lock date: %(lock_date)s "
                        "for %(journal_type)s journals "
                        "for this organization: %(analytic_account)s.",
                        lock_date=lock_date,
                        journal_type=journal_type_name,
                        analytic_account=analytic_account.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        
        

        moves = super().create(vals_list)

        moves._check_hard_lock()
       
        moves._check_segment1_lock_date()

        return moves

    def write(self, vals):
        

        result = super().write(vals)

        self._check_hard_lock()
       
        self._check_segment1_lock_date()

        return result

    def unlink(self):
        

        self._check_hard_lock()
        
        self._check_segment1_lock_date()

        return super().unlink()