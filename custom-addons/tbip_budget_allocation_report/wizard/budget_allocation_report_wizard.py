# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BudgetAllocationReportWizard(models.TransientModel):
    _name = "tbip.budget.allocation.report.wizard"
    _description = "Budget Allocation Report Wizard"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    fiscal_year_id = fields.Many2one(
        "account.fiscal.year",
        string="Fiscal Year",
        required=True,
        domain="[('company_id', '=', company_id)]",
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
        help="Optional, Organisation view only. Filters the Allocated Budget "
             "lines by their Segment 1 (Organisation, with its children). Leave empty to include all "
             "Organisations.",
    )
    # Budget Allocation filters (empty = all)
    allocation_type = fields.Selection(
        selection="_selection_allocation_type",
        string="Allocation Type",
        help="Only Budget Allocations of this Allocation Type. Leave empty for all.",
    )
    allocation_method = fields.Selection(
        selection="_selection_allocation_method",
        string="Allocation Method",
        help="Only Budget Allocations of this Allocation Method. Leave empty for all.",
    )
    periodicity = fields.Selection(
        selection="_selection_periodicity",
        string="Periodicity",
        help="Only Budget Allocations of this Periodicity. Leave empty for all.",
    )
    view_type = fields.Selection(
        selection="_selection_view_type",
        string="View Type",
        required=True,
        default="account",
        help="Account / Economic Segment: accounts are the rows "
             "(no Organisation).\n"
             "Organisation: Organisations (and their child Organisations) "
             "are the rows and the accounts of the Economic Segment Level are the columns.",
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

    @api.model
    def _selection_allocation_type(self):
        return self.env["tbip.budget.allocation.report"]._get_filter_selection("allocation_type")

    @api.model
    def _selection_allocation_method(self):
        return self.env["tbip.budget.allocation.report"]._get_filter_selection("allocation_method")

    @api.model
    def _selection_periodicity(self):
        return self.env["tbip.budget.allocation.report"]._get_filter_selection("periodicity")

    @api.model
    def _selection_view_type(self):
        return self.env["tbip.budget.allocation.report"]._get_view_type_selection()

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
            "allocation_type": self.allocation_type or False,
            "allocation_method": self.allocation_method or False,
            "periodicity": self.periodicity or False,
            "view_type": self.view_type or "account",
            "coa_level": self.coa_level,
        }

    def action_view_report(self):
        self.ensure_one()
        if not self.company_id or not self.fiscal_year_id:
            raise UserError(_("Company and Fiscal Year are required."))
        # "There is no Economic Sector with level X" when the level is unknown
        self.env["tbip.budget.allocation.report"]._check_coa_level(
            self.company_id, self.coa_level
        )

        options = self._get_report_options()
        # raises the "No Budget Allocation data ..." warning
        self.env["tbip.budget.allocation.report"].check_has_data(options)

        return {
            "type": "ir.actions.client",
            "tag": "tbip_budget_allocation_report",
            "name": _("Budget Allocation Report"),
            "target": "main",  # clears the breadcrumb
            # options are passed by value so the report survives the
            # transient-model vacuum and browser reloads
            "context": {
                "wizard_id": self.id,
                "report_options": options,
            },
        }