from odoo import models, fields


# ---------------------------------------------------------------------------
# "Print?" line-level selection flag for the Budget Supplimentary PDF.
#
# Same behaviour as include_in_statement_report on the Budget Statement PDF:
#   - default=False (opt-in)
#   - Three-state: none ticked -> print all, partial -> print selected,
#     all ticked -> print all
#   - When Group By is active, the flag is not applied (grouping wins)
#   - Only controls PDF inclusion, not any other behaviour
# ---------------------------------------------------------------------------

PRINT_HELP = (
    "If ticked, this line is included in the generated Budget Supplimentary PDF. "
    "If unticked, the line stays in the tab but is left out of the PDF."
)


class BudgetSupplimentaryT1Line(models.Model):
    """Tier 1 lines (supplimentary_t1_ids)."""

    _inherit = 'budget.supplimentary.t1.line'

    include_in_supplimentary_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )


class BudgetSupplimentaryFinanceLine(models.Model):
    """Financing lines (finance_line_ids)."""

    _inherit = 'budget.supplimentary.finance.line'

    include_in_supplimentary_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )
