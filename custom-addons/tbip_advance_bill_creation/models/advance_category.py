# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AdvanceCategory(models.Model):
    _name = "advance.category"
    _description = "Advance Category Master"
    _order = "sequence, name"

    # -------------------------------------------------------------------------
    # Basic Identification Fields
    # -------------------------------------------------------------------------

    name = fields.Char(
        string="Category Name",
        
        translate=True,
        help="Category label displayed on advance requests and IFMIS bills "
             "(e.g. Cash, Salary, Travel/Mission).",
    )

    code = fields.Char(
        string="Code",
        required=True,
        size=10,
        copy=False,
        help="Short code used in bill reference numbers (e.g. CASH, SAL, TRAVEL).",
    )

    advance_type = fields.Selection(
        selection=[
            ("cash_advance", "Cash Advances"),
            ("salary_advance", "Salary Advances"),
            ("contract_advance", "Contract Advances"),
            ("contingent_advance", "Contingent Advances"),
            ("official_mission_training", "Official Missions, Workshops & Training Costs"),
            ("teaching_learning_procurement", "Procurement of Teaching & Learning Equipment"),
            ("local_budget_support", "Support to Local Budget Expenditures"),
            ("foreign_debt_service", "Foreign Debt Service"),
            ("project_advance", "Project Advances"),
        ],
        string="Advance Type",
        required=True,
        help="Defines the nature of the advance and drives downstream settlement "
             "rules, journal entries, and approval workflows.",
    )

    description = fields.Text(
        string="Description",
        translate=True,
        help="Detailed narrative about this advance category — policy notes, "
             "eligibility criteria, or usage guidelines.",
    )

    active = fields.Boolean(
        string="Active",
        default=True,
        help="Uncheck to archive this category without deleting it. "
             "Archived categories no longer appear on new advance requests.",
    )

    sequence = fields.Integer(
        string="Sequence",
        default=1,
        help="Determines the display order of categories in lists and selection fields. "
             "Lower values appear first.",
    )

    # -------------------------------------------------------------------------
    # Computed / Display
    # -------------------------------------------------------------------------

    display_name = fields.Char(
        string="Display Name",
        compute="_compute_display_name",
        store=True,
    )

    advance_count = fields.Integer(
        string="Maximum Advance Count",
        default=1
    )

    maximum_amount = fields.Float(string="Maximum Amount")
    allowed_ministry_ids = fields.Many2many(
        "account.analytic.account",
        string="Allowed Ministries",
        help="Only these ministries can use this advance category.",
    )


    # -------------------------------------------------------------------------
    # Constraints
    # -------------------------------------------------------------------------

    _sql_constraints = [
        (
            "code_unique",
            "UNIQUE(code)",
            "An advance category with this code already exists. "
            "The code must be unique.",
        ),
        (
            "name_unique",
            "UNIQUE(name)",
            "An advance category with this name already exists.",
        ),
    ]

    # -------------------------------------------------------------------------
    # Compute Methods
    # -------------------------------------------------------------------------

    @api.depends("advance_type", "code")
    def _compute_display_name(self):
        selection_dict = dict(self._fields["advance_type"].selection)

        for rec in self:
            category_name = selection_dict.get(rec.advance_type, "")

            if rec.code:
                rec.display_name = f"[{rec.code}] {category_name}"
            else:
                rec.display_name = category_name


    # -------------------------------------------------------------------------
    # Python Constraints
    # -------------------------------------------------------------------------

    @api.constrains("code")
    def _check_code_format(self):
        for rec in self:
            if rec.code and not rec.code.isalnum():
                raise ValidationError(
                    _(
                        "The code '%s' is invalid. "
                        "Only alphanumeric characters are allowed (no spaces or symbols).",
                        rec.code,
                    )
                )

    # -------------------------------------------------------------------------
    # ORM Overrides
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].upper()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("code"):
            vals["code"] = vals["code"].upper()
        return super().write(vals)

    def name_get(self):
        """Show [CODE] Name in relational dropdowns."""
        result = []
        for rec in self:
            label = f"[{rec.code}] {rec.name}" if rec.code else rec.name
            result.append((rec.id, label))
        return result
