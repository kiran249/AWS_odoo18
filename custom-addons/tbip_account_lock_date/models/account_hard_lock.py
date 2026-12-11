from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountHardLock(models.Model):
    _name = "account.hard.lock"
    _inherit = ["mail.thread"]
    _description = "Hard Lock To Date (per Fiscal Year)"
    _order = "date_from desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )

    fiscal_year_id = fields.Many2one(
        comodel_name="account.fiscal.year",
        string="Fiscal Year",
        required=True,
        domain="[('company_id', '=', company_id)]",
        ondelete="restrict",
    )

    date_from = fields.Date(
        string="Fiscal Year Start",
        related="fiscal_year_id.date_from",
        store=True,
    )
    date_to = fields.Date(
        string="Fiscal Year End",
        related="fiscal_year_id.date_to",
        store=True,
    )

    hard_lock_date = fields.Date(
        string="Lock To Date",
        required=True,
        help='Like the "Global Lock Date", but no exceptions are possible. '
             "Only enforced once the record is approved, and only for "
             "entries that fall inside this fiscal year.",
    )

    # The approval workflow is handled by a separate module; this model only
    # enforces the lock when state == "approved".
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
        ],
        string="Status",
        default="draft",
        required=True,
        copy=False,
    )

    audit_document_ids = fields.Many2many(
        "ir.attachment",
        "account_hard_lock_audit_document_rel",
        column1="hard_lock_id",
        column2="attachment_id",
        string="Completed Financial Audit Statement",
        copy=False,
        tracking=True,
    )

    # ------------------------------------------------------------------
    # Computes / onchange
    # ------------------------------------------------------------------

    @api.depends("fiscal_year_id.name")
    def _compute_name(self):
        for rec in self:
            rec.name = _(
                "Hard Lock - %(year)s",
                year=rec.fiscal_year_id.name or "",
            )

    @api.onchange("company_id")
    def _onchange_company_id(self):
        if self.fiscal_year_id.company_id != self.company_id:
            self.fiscal_year_id = False

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------

    @api.constrains("company_id", "fiscal_year_id")
    def _check_fiscal_year(self):
        for rec in self:
            if rec.fiscal_year_id.company_id != rec.company_id:
                raise ValidationError(
                    _("The fiscal year must belong to the selected company.")
                )
            if self.search_count([
                ("id", "!=", rec.id),
                ("company_id", "=", rec.company_id.id),
                ("fiscal_year_id", "=", rec.fiscal_year_id.id),
            ]):
                raise ValidationError(
                    _(
                        "A hard lock already exists for fiscal year "
                        "%(year)s of company %(company)s.",
                        year=rec.fiscal_year_id.display_name,
                        company=rec.company_id.display_name,
                    )
                )

    @api.constrains("hard_lock_date", "fiscal_year_id")
    def _check_date_in_fiscal_year(self):
        for rec in self:
            if not (rec.date_from <= rec.hard_lock_date <= rec.date_to):
                raise ValidationError(
                    _(
                        "The hard lock date must fall inside fiscal year "
                        "%(year)s (%(date_from)s to %(date_to)s).",
                        year=rec.fiscal_year_id.display_name,
                        date_from=rec.date_from,
                        date_to=rec.date_to,
                    )
                )
    # ------------------------------------------------------------------
    # Lock lookup used by res.company / account.move / payments / orders
    # ------------------------------------------------------------------
    @api.model
    def _get_hard_lock_date(self, company, date_):
        """Return the hard lock date that blocks `date_`, or False.

        Only APPROVED records are considered, and only the record whose
        fiscal year contains `date_`. Parent companies are included, as
        with the previous company-level hard lock.
        """
        if not date_:
            return False

        violated = False
        companies = company.sudo().with_context(active_test=False).parent_ids
        locks = self.sudo().search([
            ("company_id", "in", companies.ids),
            ("state", "=", "approved"),
            ("date_from", "<=", date_),
            ("date_to", ">=", date_),
        ])
        for lock in locks:
            if date_ <= lock.hard_lock_date:
                violated = (
                    max(violated, lock.hard_lock_date)
                    if violated
                    else lock.hard_lock_date
                )
        return violated