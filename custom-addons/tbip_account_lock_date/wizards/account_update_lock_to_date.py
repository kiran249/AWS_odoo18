from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import ValidationError

LOCK_FIELDS = [
    "sale_lock_date",
    "purchase_lock_date",
    "bank_lock_date",
    "cash_lock_date",
    "credit_lock_date",
    "general_lock_date",
]


class AccountUpdateLockToDate(models.Model):
    _name = "account.update.lock_to_date"
    _description = "Account Update Lock To Date"

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.user.company_id,
    )

    sale_lock_to_date = fields.Date(
        string="Sales Lock To Date",
        help="Prevents creation and modification of entries in sales journals "
             "posterior to the defined date inclusive.",
    )

    purchase_lock_to_date = fields.Date(
        string="Purchase Lock To Date",
        help="Prevents creation and modification of entries in purchase journals "
             "posterior to the defined date inclusive.",
    )

    fiscalyear_lock_to_date = fields.Date(
        string="Global Lock To Date",
        help="No users can edit accounts posterior to this date. "
             "Use it for fiscal year locking for example.",
    )

    journal_type_ids = fields.One2many(
        comodel_name="account.journal.type.master.data",
        inverse_name="lock_wizard_id",
        string="Journal Types",
        help="Journal types to which the lock date configuration applies.",
    )

    @api.onchange("fiscalyear_lock_to_date")
    def _onchange_fiscalyear_lock_to_date(self):
        company = self.env.user.company_id

        if self.fiscalyear_lock_to_date == company.fiscalyear_lock_to_date:
            return

        for line in self.journal_type_ids:
            for field in LOCK_FIELDS:
                line[field] = self.fiscalyear_lock_to_date

    @api.model
    def default_get(self, field_list):
        res = super().default_get(field_list)

        company = self.env.user.company_id

        res.update({
            "company_id": company.id,
            "sale_lock_to_date": company.sale_lock_to_date,
            "purchase_lock_to_date": company.purchase_lock_to_date,
            "fiscalyear_lock_to_date": company.fiscalyear_lock_to_date,
        })

        if "journal_type_ids" in field_list:
            # All top-level Segment 1 organizations.
            organizations = self.env["account.analytic.account"].search([
                ("plan_id.segments", "=", "segment1"),
                ("parent_id", "=", False),
            ])

            # Existing company-level configuration, keyed by organization.
            existing_lines = {
                line.segment1_id.id: line
                for line in company.company_journal_type_ids
                if line.segment1_id
            }

            journal_type_commands = []
            for organization in organizations:
                line = existing_lines.get(organization.id)
                values = {
                    "segment1_id": organization.id,
                    "analytic_account_id": organization.id,
                    "company_id": company.id,
                }
                # Preserve existing dates when a configuration exists.
                for field in LOCK_FIELDS:
                    values[field] = line[field] if line else False
                journal_type_commands.append((0, 0, values))

            res["journal_type_ids"] = journal_type_commands

        return res

    def _check_execute_allowed(self):
        self.ensure_one()

        has_adviser_group = self.env.user.has_group(
            "account.group_account_manager"
        )

        if not (has_adviser_group or self.env.uid == SUPERUSER_ID):
            raise ValidationError(
                _("You are not allowed to execute this action.")
            )

    @staticmethod
    def _lock_vals(line):
        return {field: line[field] for field in LOCK_FIELDS}

    def execute(self):
        self.ensure_one()
        self._check_execute_allowed()

        company = self.company_id.sudo()
        JournalTypeMaster = self.env["account.journal.type.master.data"].sudo()

        # The wizard sets every account in each tree explicitly, so the
        # parent -> child propagation in account.analytic.account.write()
        # is skipped here to avoid redundant (and recursive) work.
        Account = self.env["account.analytic.account"].sudo().with_context(
            skip_lock_propagation=True
        )

        # =========================================================
        # 1. CLEAR LOCK DATES FOR REMOVED ORGANIZATIONS AND CHILDREN
        # =========================================================
        current_organizations = self.journal_type_ids.mapped("segment1_id")
        removed_organizations = (
            company.company_journal_type_ids.mapped("segment1_id")
            - current_organizations
        )

        if removed_organizations:
            removed_accounts = Account.search([
                ("id", "child_of", removed_organizations.ids),
            ])
            removed_accounts.write({"fiscalyear_lock_to_date": False})
            removed_accounts.journal_type_ids.unlink()

        # =========================================================
        # 2. UPDATE COMPANY-LEVEL LOCK DATES
        # =========================================================
        company.write({
            "sale_lock_to_date": self.sale_lock_to_date,
            "purchase_lock_to_date": self.purchase_lock_to_date,
            "fiscalyear_lock_to_date": self.fiscalyear_lock_to_date,
        })

        # =========================================================
        # 3 + 4. REPLACE COMPANY O2M RECORDS (one unlink, one create)
        # =========================================================
        company.company_journal_type_ids.unlink()
        JournalTypeMaster.create([
            {
                "company_id": company.id,
                "segment1_id": line.segment1_id.id,
                **self._lock_vals(line),
            }
            for line in self.journal_type_ids
        ])

        # =========================================================
        # 5. UPDATE ORGANIZATION LOCK CONFIGURATION
        #
        # Each organization tree gets ONLY its own wizard line.
        # Collect everything first, then write/unlink/create in batch.
        # =========================================================
        all_accounts = Account.browse()
        new_lines = []

        for line in self.journal_type_ids.filtered("segment1_id"):
            accounts = Account.search([
                ("id", "child_of", line.segment1_id.id),
            ])
            all_accounts |= accounts
            lock_vals = self._lock_vals(line)
            new_lines.extend(
                {
                    "analytic_account_id": account.id,
                    "segment1_id": account.id,
                    **lock_vals,
                }
                for account in accounts
            )

        if all_accounts:
            all_accounts.write({
                "fiscalyear_lock_to_date": self.fiscalyear_lock_to_date,
            })
            all_accounts.journal_type_ids.unlink()
            JournalTypeMaster.create(new_lines)

        return {"type": "ir.actions.act_window_close"}