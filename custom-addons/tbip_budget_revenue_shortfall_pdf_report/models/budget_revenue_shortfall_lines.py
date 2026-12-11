from odoo import models, fields


# ---------------------------------------------------------------------------
# "Print?" line-level selection flag for the Revenue Shortfall PDF.
#
# Same behaviour as include_in_statement_report on the Budget Statement PDF:
#   - default=False (opt-in)
#   - Three-state: none ticked -> print all, partial -> print selected,
#     all ticked -> print all
#   - When Group By is active, the flag is not applied (grouping wins)
#   - Only controls PDF inclusion, not any other behaviour
# ---------------------------------------------------------------------------

PRINT_HELP = (
    "If ticked, this line is included in the generated Revenue Shortfall PDF. "
    "If unticked, the line stays in the tab but is left out of the PDF."
)


class RevenueShortfallLines(models.Model):
    """Revenue Shortfall lines (line_ids)."""

    _inherit = 'revenue.shortfall.lines'

    include_in_shortfall_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )


class ExpenditureAdjustmentLines(models.Model):
    """Adjusted Expenditure Budget lines (expenditure_line_ids)."""

    _inherit = 'expenditure.adjustment.lines'

    include_in_shortfall_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )


class RevenueShortfallFinanceLine(models.Model):
    """Financing lines (finance_line_ids)."""

    _inherit = 'revenue.shortfall.finance.line'

    include_in_shortfall_report = fields.Boolean(
        string="Print?",
        default=False,
        help=PRINT_HELP,
    )
