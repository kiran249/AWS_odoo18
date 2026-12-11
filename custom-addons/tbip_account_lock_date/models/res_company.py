from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.addons.account.models.account_move import BYPASS_LOCK_CHECK
from dateutil.relativedelta import relativedelta

SOFT_LOCK_TO_DATE_FIELDS = [
    "fiscalyear_lock_to_date",
    "sale_lock_to_date",
    "purchase_lock_to_date",
]

# The hard lock now lives in its own model (account.hard.lock).
LOCK_TO_DATE_FIELDS = [
    *SOFT_LOCK_TO_DATE_FIELDS,
]


class ResCompany(models.Model):
    _inherit = "res.company"

    sale_lock_to_date = fields.Date(
        string="Sales Lock To Date",
        tracking=True,
        help="Prevents creation and modification of entries in sales journals "
        "posterior to the defined date inclusive.",
    )

    purchase_lock_to_date = fields.Date(
        string="Purchase Lock To Date",
        tracking=True,
        help="Prevents creation and modification of entries in purchase journals "
        "posterior to the defined date inclusive.",
    )

    fiscalyear_lock_to_date = fields.Date(
        string="Global Lock To Date",
        tracking=True,
        help="No users can edit accounts posterior to this date."
        " Use it for fiscal year locking for example.",
    )

    hard_lock_ids = fields.One2many(
        "account.hard.lock",
        "company_id",
        string="Hard Locks",
    )

    company_journal_type_ids = fields.One2many(
        "account.journal.type.master.data",
        "company_id",
        string="Journal Types",
    )

    user_fiscalyear_lock_to_date = fields.Date(
        compute="_compute_user_fiscalyear_lock_to_date"
    )

    user_sale_lock_to_date = fields.Date(
        compute="_compute_user_sale_lock_to_date"
    )

    user_purchase_lock_to_date = fields.Date(
        compute="_compute_user_purchase_lock_to_date"
    )

    user_hard_lock_to_date = fields.Date(
        compute="_compute_user_hard_lock_to_date"
    )

    

    @api.depends("fiscalyear_lock_to_date")
    @api.depends_context("uid", "ignore_exceptions")
    def _compute_user_fiscalyear_lock_to_date(self):
        ignore_exceptions = bool(
            self.env.context.get("ignore_exceptions", False)
        )

        for company in self:
            company.user_fiscalyear_lock_to_date = (
                company._get_user_lock_to_date(
                    "fiscalyear_lock_to_date",
                    ignore_exceptions,
                )
            )

    @api.depends("sale_lock_to_date")
    @api.depends_context("uid", "ignore_exceptions")
    def _compute_user_sale_lock_to_date(self):
        ignore_exceptions = bool(
            self.env.context.get("ignore_exceptions", False)
        )

        for company in self:
            company.user_sale_lock_to_date = company._get_user_lock_to_date(
                "sale_lock_to_date",
                ignore_exceptions,
            )

    @api.depends("purchase_lock_to_date")
    @api.depends_context("uid", "ignore_exceptions")
    def _compute_user_purchase_lock_to_date(self):
        ignore_exceptions = bool(
            self.env.context.get("ignore_exceptions", False)
        )

        for company in self:
            company.user_purchase_lock_to_date = (
                company._get_user_lock_to_date(
                    "purchase_lock_to_date",
                    ignore_exceptions,
                )
            )

    @api.depends("hard_lock_ids.state", "hard_lock_ids.hard_lock_date")
    def _compute_user_hard_lock_to_date(self):
        # Informational summary: latest APPROVED hard lock date. The real,
        # fiscal-year-wise enforcement is account.hard.lock._get_hard_lock_date()
        for company in self:
            dates = (
                company.with_context(active_test=False)
                .sudo()
                .parent_ids.hard_lock_ids.filtered(
                    lambda lock: lock.state == "approved"
                )
                .mapped("hard_lock_date")
            )
            company.user_hard_lock_to_date = max(dates) if dates else False

    def _validate_locks(self, values):
        res = super()._validate_locks(values)

        # Hard lock validation (immutability, draft entries) now lives in
        # account.hard.lock (action_approve / write).

        self.env["res.company"].invalidate_model(
            fnames=[
                f"user_{field}"
                for field in LOCK_TO_DATE_FIELDS
                if field in values
            ]
        )

        return res

    def _get_user_lock_to_date(
        self,
        soft_lock_to_date_field,
        ignore_exceptions=False,
    ):
        self.ensure_one()

        soft_lock_to_date = False

        # We need sudo, since we might not have access to a parent company.
        for company in self.sudo().parent_ids:
            if company[soft_lock_to_date_field]:
                if ignore_exceptions:
                    exception = None
                else:
                    exception = self.env[
                        "account.lock_exception"
                    ].search(
                        [
                            ("state", "=", "active"),
                            "|",
                            ("user_id", "=", None),
                            ("user_id", "=", self.env.user.id),
                            (
                                soft_lock_to_date_field,
                                ">",
                                company[soft_lock_to_date_field],
                            ),
                            ("company_id", "=", company.id),
                        ],
                        order="lock_date asc NULLS FIRST",
                        limit=1,
                    )

                if exception:
                    soft_lock_to_date = (
                        min(
                            soft_lock_to_date,
                            exception[soft_lock_to_date_field],
                        )
                        if soft_lock_to_date
                        and exception[soft_lock_to_date_field]
                        else soft_lock_to_date
                        or exception[soft_lock_to_date_field]
                        or False
                    )
                else:
                    soft_lock_to_date = (
                        min(
                            soft_lock_to_date,
                            company[soft_lock_to_date_field],
                        )
                        if soft_lock_to_date
                        and company[soft_lock_to_date_field]
                        else soft_lock_to_date
                        or company[soft_lock_to_date_field]
                        or False
                    )

        return soft_lock_to_date

    def _get_user_fiscal_lock_to_date(
        self,
        journal,
        ignore_exceptions=False,
    ):
        self.ensure_one()

        company = self.with_context(
            ignore_exceptions=ignore_exceptions
        )

        lock = (
            min(
                company.user_fiscalyear_lock_to_date,
                company.user_hard_lock_to_date,
            )
            if company.user_fiscalyear_lock_to_date
            and company.user_hard_lock_to_date
            else company.user_fiscalyear_lock_to_date
            or company.user_hard_lock_to_date
            or False
        )

        # Apply journal-specific lock dates only when the journal
        # type has been configured for the company.
        configured_journal_types = company.journal_type_ids.mapped("name")

        if journal.type not in configured_journal_types:
            return lock

        if journal.type == "sale":
            lock = (
                min(
                    company.user_sale_lock_to_date,
                    lock,
                )
                if company.user_sale_lock_to_date and lock
                else company.user_sale_lock_to_date
                or lock
                or False
            )

        elif journal.type == "purchase":
            lock = (
                min(
                    company.user_purchase_lock_to_date,
                    lock,
                )
                if company.user_purchase_lock_to_date and lock
                else company.user_purchase_lock_to_date
                or lock
                or False
            )

        return lock

    def _get_violated_soft_lock_to_date(
        self,
        soft_lock_to_date_field,
        date,
    ):
        violated_date = None

        if not self:
            return violated_date

        self.ensure_one()

        user_lock_to_date_field = f"user_{soft_lock_to_date_field}"

        lock_date = self.with_context(
            ignore_exceptions=False
        )[user_lock_to_date_field]

        if lock_date and date <= lock_date:
            violated_date = lock_date

        return violated_date

    def _get_lock_to_date_violations(
        self,
        accounting_date,
        fiscalyear=True,
        sale=True,
        purchase=True,
        hard=True,
        journal=None,
    ):
        self.ensure_one()

        locks = []

        if not accounting_date:
            return locks

        # If journal types are configured, the fiscal year lock
        # applies only to the selected journal types.
        #
        # If no journal types are configured, the fiscal year lock
        # applies to all journals as before.
        if fiscalyear:
            apply_fiscalyear_lock = True

            if self.journal_type_ids:
                apply_fiscalyear_lock = (
                    journal
                    and journal.type in self.journal_type_ids.mapped("name")
                )

            if apply_fiscalyear_lock:
                violated_date = self._get_violated_soft_lock_to_date(
                    "fiscalyear_lock_to_date",
                    accounting_date,
                )

                if violated_date:
                    locks.append(
                        (violated_date, "fiscalyear_lock_to_date")
                    )

        # Hard lock: approved record of the fiscal year of accounting_date.
        if hard:
            hard_lock_date = self.env["account.hard.lock"]._get_hard_lock_date(
                self, accounting_date
            )

            if hard_lock_date:
                locks.append((hard_lock_date, "hard_lock_date"))

        return locks

    def _check_hard_lock_to_date(self, dates):
        
        if self.env.context.get("bypass_lock_check") is BYPASS_LOCK_CHECK:
           
            return

        self.ensure_one()

        HardLock = self.env["account.hard.lock"]

        for date in dates:
            if not date:
                continue

            # Only an APPROVED lock of the fiscal year that `date` belongs
            # to can block it.
            hard_lock_date = HardLock._get_hard_lock_date(self, date)

            if hard_lock_date:
                raise ValidationError(
                    _(
                        "You cannot add or modify entries prior to "
                        "and inclusive of the Hard Lock Date: %(lock_date)s.",
                        lock_date=hard_lock_date,
                    )
                )

    def _check_journal_type_lock_to_date(
        self,
        journal_type,
        dates,
    ):
        if self.env.context.get("bypass_lock_check") is BYPASS_LOCK_CHECK:
            return

        self.ensure_one()

        # Global Lock Date has priority.
        global_lock_date = self.user_fiscalyear_lock_to_date

        if global_lock_date:
            
            lock_date = global_lock_date
            lock_name = _("Global Lock Date")

        else:
            # No global lock, so check the journal type lock.
            journal_type_line = self.company_journal_type_ids.filtered(
                lambda line:
                    line.journal_type_id
                    and line.journal_type_id.journal_type == journal_type
            )[:1]

            if not journal_type_line:
                
                return

            lock_date = journal_type_line.lock_date

            if not lock_date:
                
                return

            lock_name = _(
                "%(journal_type)s Lock Date",
                journal_type=journal_type_line.journal_type_id.name,
            )

        for date in dates:
            if date and date <= lock_date:
                raise ValidationError(
                    _(
                        "You cannot add or modify entries prior to "
                        "and inclusive of the %(lock_name)s: %(lock_date)s.",
                        lock_name=lock_name,
                        lock_date=lock_date,
                    )
                )
    def write(self, values):
        companies = super().write(values)

        changed_soft_lock_fields = [
            field
            for field in SOFT_LOCK_TO_DATE_FIELDS
            if field in values
        ]

        for company in self:
            active_exceptions = self.env[
                "account.lock_exception"
            ].search(
                self.env[
                    "account.lock_exception"
                ]._get_active_exceptions_to_domain(
                    company,
                    changed_soft_lock_fields,
                ),
            )

            active_exceptions._recreate()

        return companies