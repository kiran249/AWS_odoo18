# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ExpenditureBudgetReportWizard(models.TransientModel):
    _name = "tbip.expenditure.budget.report.wizard"
    _description = "Expenditure Budget Report Wizard"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    fiscal_year_id = fields.Many2one(
        "account.fiscal.year",
        string="Budget Year",
        required=True,
        domain="[('company_id', '=', company_id)]",
    )
    # Hidden, not required: empty = all individual Budget Statement menus.
    budget_type = fields.Selection(
        selection="_selection_budget_type",
        string="Budget Type",
        help="Recurrent Expenditure = T1 / T2 Recurrent and EBF "
             "Budget Statements.\nCapital Expenditure = T1 Capital "
             "Expenditure Budget Statements.\nLeave empty to include all.",
    )
    account_id = fields.Many2one(
        "account.account",
        string="Account",
        domain="[('company_ids', 'in', [company_id])]",
        context={"show_parent_account": True},
        help="Optional. When set, the report starts from this account and "
             "shows only its descendants. Leave empty for all accounts.",
    )
    # Organisation = Segment 1 of the analytic structure
    organisation_id = fields.Many2one(
        "account.analytic.account",
        string="Organisation",
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Optional, Organisation view only. Filters Budget Statements "
             "by their Segment 1 (Organisation). Leave empty to include all "
             "Organisations.",
    )
    view_type = fields.Selection(
        selection="_selection_view_type",
        string="View Type",
        required=True,
        default="account",
        help="Account / Economic Segment: accounts are the rows "
             "(no Organisation).\n"
             "Organisation: Organisations (and their child Organisations) "
             "are the rows and the COA level-2 accounts are the columns.",
    )

   
    coa_level = fields.Integer(
        string="Economic Segment Level",
        default=2,
        help="Chart of Accounts level (coa_level of tbip_account_parent, "
             "1 = top chapters).\n"
             "Account view: the account tree unfolds down to this level only "
             "(amounts include all lower levels).\n"
             "Organisation view: every account of this level is a column.",
    )

    ceiling_type_ids = fields.Many2many(
        "budget.ceiling.type",
        "tbip_expenditure_budget_report_wiz_type_rel",
        "wizard_id",
        "ceiling_type_id",
        string="Ceiling Types",
        domain=[("type", "in", (
            "recurrent_expenditure",
            "centrally_managed_expenses",
            "technical_expenditure",
            "capital_expenditure",
        ))],
        help="Optional. Leave empty to include every expenditure Ceiling Type.",
    )

    @api.model
    def _selection_budget_type(self):
        return self.env["tbip.expenditure.budget.report"]._get_budget_type_selection()

    @api.model
    def _selection_view_type(self):
        return self.env["tbip.expenditure.budget.report"]._get_view_type_selection()

    @api.onchange("view_type")
    def _onchange_view_type(self):
        # the Organisation filter is only offered in the Organisation view
        if self.view_type != "organisation":
            self.organisation_id = False

    @api.onchange("company_id")
    def _onchange_company_id(self):
        if self.fiscal_year_id and self.fiscal_year_id.company_id != self.company_id:
            self.fiscal_year_id = False
        if self.account_id and self.company_id not in self.account_id.company_ids:
            self.account_id = False

    def _get_report_options(self):
        self.ensure_one()
        return {
            "company_id": self.company_id.id,
            "fiscal_year_id": self.fiscal_year_id.id,
            "account_id": self.account_id.id or False,
            "organisation_id": (
                self.organisation_id.id if self.view_type == "organisation" else False
            ),
            "budget_type": self.budget_type or False,
            "view_type": self.view_type or "account",
            "coa_level": self.coa_level,
            "ceiling_type_ids": self.ceiling_type_ids.ids,
        }

    def action_view_report(self):
        self.ensure_one()
        if not self.company_id or not self.fiscal_year_id:
            raise UserError(_("Company and Budget Year are required."))
        # "There is no Economic Sector with level X" when the level is unknown
        self.env["tbip.expenditure.budget.report"]._check_coa_level(
            self.company_id, self.coa_level
        )

        options = self._get_report_options()
        # raises the "No Expenditure Budget data ..." warning
        self.env["tbip.expenditure.budget.report"].check_has_data(options)

        return {
            "type": "ir.actions.client",
            "tag": "tbip_expenditure_budget_report",
            "name": _("Expenditure Budget Report"),
            "target": "main",  # clears the breadcrumb
            # options are passed by value so the report survives the
            # transient-model vacuum and browser reloads
            "context": {
                "wizard_id": self.id,
                "report_options": options,
            },
        }