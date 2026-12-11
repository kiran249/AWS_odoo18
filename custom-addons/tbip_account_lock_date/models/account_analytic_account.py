from odoo import api, fields, models

LOCK_FIELDS = [
    "sale_lock_date",
    "purchase_lock_date",
    "bank_lock_date",
    "cash_lock_date",
    "credit_lock_date",
    "general_lock_date",
]


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    fiscalyear_lock_to_date = fields.Date(
        string="Global Lock To Date",
        help="No users can edit accounts posterior to this date. "
             "Use it for fiscal year locking for example.",
    )

    plan_segments = fields.Selection(
        related="plan_id.segments",
        string="Plan Segments",
    )

    journal_type_ids = fields.One2many(
        comodel_name="account.journal.type.master.data",
        inverse_name="analytic_account_id",
        string="Journal Types",
    )

    @api.onchange("fiscalyear_lock_to_date")
    def _onchange_fiscalyear_lock_to_date(self):
        # Only affects this account's own lines in the open form.
        # Children are handled in write() when the record is saved.
        for line in self.journal_type_ids:
            for field in LOCK_FIELDS:
                line[field] = self.fiscalyear_lock_to_date

    def write(self, vals):
        result = super().write(vals)

        # Set when the descendants are being written by the propagation
        # below, or by the lock-date wizard which handles every account
        # itself. Prevents the recursive cascade.
        if self.env.context.get("skip_lock_propagation"):
            return result

        if "fiscalyear_lock_to_date" not in vals and "journal_type_ids" not in vals:
            return result

        # All descendants (every level) of all records in self, in ONE search.
        descendants = self.sudo().search([("id", "child_of", self.ids)]) - self
        if not descendants:
            return result

        descendants = descendants.with_context(skip_lock_propagation=True)

        # Global fiscal-year lock date: parent -> whole subtree.
        if "fiscalyear_lock_to_date" in vals:
            date = vals["fiscalyear_lock_to_date"]
            descendants.write({"fiscalyear_lock_to_date": date})
            descendants.journal_type_ids.write(
                {field: date for field in LOCK_FIELDS}
            )

        # Individual lock dates edited on the parent's journal lines.
        if "journal_type_ids" in vals:
            update_vals = {}
            for command in vals["journal_type_ids"]:
                # One2many UPDATE command: (1, line_id, values)
                if command[0] != 1:
                    continue
                update_vals.update({
                    field: value
                    for field, value in command[2].items()
                    if field in LOCK_FIELDS
                })

            if update_vals:
                descendants.journal_type_ids.write(update_vals)

        return result