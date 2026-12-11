from odoo import models, fields


# ----------------------------------------------------------------------------
# "Print?" line-level selection flag for the Budget Circular PDF.
#
# Same concept as `include_in_plan_report` on procurement.plan.line in
# tbip_procurement_plan_pdf_report: a per-record checkbox shown as a column on
# the annex tabs of the Budget Circular form. At print time the annex records
# are filtered with:
#
#     selected_lines = lines.filtered(lambda l: l.include_in_circular_report)
#
# The flag ONLY controls whether the row reaches the PDF. It has no domain, no
# compute, no onchange and no effect on the line's own data, totals, filters,
# group-by or fold/unfold behaviour.
#
# default=False: opt-in printing. Each line starts unticked; the user selects
# only the rows they want to appear in the generated PDF. Odoo back-fills False
# for every existing row when the column is created, so existing PDFs will print
# nothing until rows are explicitly selected — which is the intended behaviour.
# To switch back to opt-out (all lines printed unless unticked), change both
# default=False below to default=True — nothing else needs touching.
# ----------------------------------------------------------------------------


class BudgetCeilingTier1Detail(models.Model):
    """Annex-Revenue and Annex-Expenditure lines.

    Both tabs show budget.ceiling.tier1.detail records — Annex-Revenue filters
    on ceiling_type_code in tax/non_tax/centrally_managed, Annex-Expenditure on
    the expenditure types (see BudgetCircular._get_annex_lines). One field on
    this single model therefore serves both annexes; the Select All / Deselect
    All buttons stay scoped per tab because they reuse _get_annex_lines.
    """

    _inherit = 'budget.ceiling.tier1.detail'

    include_in_circular_report = fields.Boolean(
        string="Print?",
        default=False,
        help="If ticked, this line is included in the generated Budget "
             "Circular PDF. If unticked, the line stays in the tab but is "
             "left out of the PDF.",
    )


class AuthDocumentRecord(models.Model):
    """Annex-3 lines (document_record_ids, the Supporting Documents tab)."""

    _inherit = 'auth.document.record'

    include_in_circular_report = fields.Boolean(
        string="Print?",
        default=False,
        help="If ticked, this document row is included in the generated "
             "Budget Circular PDF (Annex-3). If unticked, the row stays in "
             "the tab but is left out of the PDF.",
    )
