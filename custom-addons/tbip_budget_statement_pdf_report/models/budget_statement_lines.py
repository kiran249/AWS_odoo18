from odoo import models, fields


# ---------------------------------------------------------------------------
# "Print?" line-level selection flag for the Budget Statement PDF.
#
# Works identically to include_in_circular_report on the circular module:
#   - default=False (opt-in)
#   - Three-state: none ticked → print all, partial → print selected,
#     all ticked → print all
#   - Only controls PDF inclusion, not any other behaviour
# ---------------------------------------------------------------------------

PRINT_HELP = (
    "If ticked, this line is included in the generated Budget Statement PDF. "
    "If unticked, the line stays in the tab but is left out of the PDF."
)


class BudgetStatementRevenueLine(models.Model):
    """Revenue Statement lines (revenue_line_ids)."""

    _inherit = 'budget.statement.revenue.line'

    include_in_statement_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )


class BudgetStatementExpenditureLine(models.Model):
    """Expenditure Statement lines.

    Shared by:
      expenditure_line_ids              — Recurrent / Capital (non-state)
      recurrent_expenditure_line_ids    — State Recurrent
      capital_expenditure_line_ids      — State Capital
      extra_budgetary_fund_line_ids     — EBF Expenditure
    One Boolean on this model covers all four tabs.
    """

    _inherit = 'budget.statement.expenditure.line'

    include_in_statement_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )

class BudgetStatementAdditionalDetails(models.Model):
    """Additional Details lines (additional_details_ids)."""

    _inherit = 'budget.statement.additional.details'

    include_in_statement_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )