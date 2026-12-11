from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class MassSSOCollection(models.Model):
    _name = "mass.sso.collection"
    _description = "Mass SSO Collection"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(
        string="Reference", readonly=True, copy=False,
        default=lambda self: _("New"),
    )
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")

    # segment1 = fields.Many2one(
    #     comodel_name="account.analytic.account",
    #     string="Organization",
    #     required=True,
    #     domain=[("plan_id.segments", "=", "segment1")],
    # )
    fiscal_year_id = fields.Many2one(
        "account.fiscal.year", string="Fiscal Year", required=True)
    sso_type = fields.Selection(
        selection=[("from_employer", "From Employer")],
        string="SSO Type", readonly=True, default="from_employer",
    )
    month = fields.Selection(
    [
        ("1", "January"), ("2", "February"), ("3", "March"),
        ("4", "April"), ("5", "May"), ("6", "June"),
        ("7", "July"), ("8", "August"), ("9", "September"),
        ("10", "October"), ("11", "November"), ("12", "December"),
    ],
    required=True,
    copy=False,
    )
    state = fields.Selection(
        [("draft", "Draft"), ("billed", "Billed")],
        default="draft", tracking=True, copy=False,
    )
    line_ids = fields.One2many(
        "mass.sso.collection.line", "collection_id", string="Payroll Lines", copy=False)
    total_employer_contribution = fields.Monetary(
        compute="_compute_total", store=True, currency_field="currency_id")
    bill_id = fields.Many2one("account.move", string="Mass SSO Bill", readonly=True, copy=False)

    @api.depends("line_ids.employer_contribution")
    def _compute_total(self):
        for rec in self:
            rec.total_employer_contribution = sum(rec.line_ids.mapped("employer_contribution"))

    # @api.model
    # def default_get(self, fields_list):
    #     res = super().default_get(fields_list)
    #     user = self.env.user
    #     if "segment1" in fields_list and user.segment1_id:
    #         res["segment1"] = user.segment1_id.id
    #     return res

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = seq.next_by_code("mass.sso.collection") or _("New")
        return super().create(vals_list)

    @api.onchange("fiscal_year_id", "month")
    def _onchange_clear_lines(self):
        self.line_ids = [Command.clear()]

    # ------------------------------------------------------------------
    # Fetch
    # ------------------------------------------------------------------
    def action_fetch_payrolls(self):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Only a draft collection can fetch payrolls."))

        payroll_lines = self.env["payroll.import.line"].search([
            ("payroll_import_id.state", "=", "approved"),
            ("payroll_import_id.month", "=", self.month),            # new
            ("fiscal_year_id", "=", self.fiscal_year_id.id),
            # ("segment1", "child_of", self.segment1.id),
            ("employer_contribution", ">", 0),
        ])

        # skip lines already collected by another billed Mass SSO collection
        taken = self.env["mass.sso.collection.line"].search([
            ("payroll_line_id", "in", payroll_lines.ids),
            ("collection_id", "!=", self.id),
            ("collection_id.state", "=", "billed"),
        ]).payroll_line_id
        payroll_lines -= taken

        if not payroll_lines:
            raise UserError(_(
                "No approved payroll lines with an employer contribution were found for "
                "%(month)s, fiscal year %(fy)s.",
                # org=self.segment1.display_name,
                month=dict(self._fields["month"].selection)[self.month],
                fy=self.fiscal_year_id.display_name))

        self.line_ids = [Command.clear()] + [
            Command.create({
                "payroll_line_id": line.id,
                "payroll_import_id": line.payroll_import_id.id,
                "employee_id": line.employee_id.id,
                "segment1": line.segment1.id,
                "employer_contribution": line.employer_contribution,
            })
            for line in payroll_lines
        ]
        return True

    # ------------------------------------------------------------------
    # Create the pension bill
    # ------------------------------------------------------------------
    def action_create_bill(self):
        self.ensure_one()
        company = self.company_id

        if self.bill_id or self.state == "billed":
            raise UserError(_("The Mass SSO bill has already been created."))
        if not self.line_ids:
            raise UserError(_("Fetch the payrolls first."))

        # re-check, because things can change between fetch and billing
        # allowed = set(self.env["account.analytic.account"].search(
        #     [("id", "child_of", self.segment1.id)]).ids)
        # outside = self.line_ids.filtered(lambda l: l.segment1.id not in allowed)
        # if outside:
        #     raise UserError(_(
        #         "These employees are not under %(org)s:\n%(names)s",
        #         org=self.segment1.display_name,
        #         names="\n".join(outside.mapped("employee_id.display_name"))))
        not_approved = self.line_ids.payroll_import_id.filtered(lambda p: p.state != "approved")
        if not_approved:
            raise UserError(_(
                "These payrolls are no longer approved: %s. Fetch the payrolls again.",
                ", ".join(not_approved.mapped("name"))))

        total = sum(self.line_ids.mapped("employer_contribution"))
        if not total:
            raise UserError(_("The total employer contribution is zero."))

        sso_partner = self.env["res.partner"].search([("is_sso", "=", True)], limit=1)
        if not sso_partner:
            raise UserError(_("Please configure the SSO partner (Is SSO) to create the pension bill."))

        pension_product = self.env["product.product"].search([
            ("is_pension", "=", True),
            "|", ("company_id", "=", False), ("company_id", "=", company.id),
        ], limit=1)
        if not pension_product:
            raise UserError(_("Please configure a product with 'Pension' enabled."))

        pension_bill = self.env["bill.type"].search([("bill_type", "=", "pension_bill")], limit=1)
        if not pension_bill:
            raise UserError(_("The bill type 'Pension Bill' is not configured."))

        line_vals = {
            "product_id": pension_product.id,
            "name": "Contribution from Employer",
            "quantity": 1.0,
            "price_unit": total,
        }
        account = company.payroll_employer_contribution_account_id
        if account:
            line_vals["account_id"] = account.id

        bill = self.env["account.move"].with_company(company).create({
            "move_type": "in_invoice",
            "company_id": company.id,
            "partner_id": sso_partner.id,
            "invoice_date": fields.Date.context_today(self),
            "ref": _("Mass SSO - %(name)s - %(month)s") % {
                        "name": self.name,
                        "month": dict(self._fields["month"].selection)[self.month],
                    },
            # "segment1": self.segment1.id,
            "bill_type_id": pension_bill.id,
            "invoice_line_ids": [(0, 0, line_vals)],
        })
        self.write({"bill_id": bill.id, "state": "billed"})
        return self.action_view_bill()

    def action_view_bill(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Mass SSO Bill"),
            "res_model": "account.move",
            "res_id": self.bill_id.id,
            "view_mode": "form",
            "target": "current",
        }


class MassSSOCollectionLine(models.Model):
    _name = "mass.sso.collection.line"
    _description = "Mass SSO Collection Line"

    collection_id = fields.Many2one("mass.sso.collection", required=True, ondelete="cascade")
    payroll_line_id = fields.Many2one("payroll.import.line", required=True, ondelete="restrict")
    payroll_import_id = fields.Many2one("payroll.import", string="Payroll")
    employee_id = fields.Many2one("hr.employee", string="Employee")
    segment1 = fields.Many2one("account.analytic.account", string="Organization")
    currency_id = fields.Many2one(related="collection_id.currency_id")
    employer_contribution = fields.Monetary(string="From Employer", currency_field="currency_id")