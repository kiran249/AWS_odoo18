import re

from odoo import models, fields, api


class PdfTemplateMixin(models.AbstractModel):
    """Inherit this on any model that should pick a master PDF template.

    Usage in a report module::

        class SaleOrder(models.Model):
            _name = 'sale.order'
            _inherit = ['sale.order', 'pdf.template.mixin']

    It adds ``pdf_template_id`` (domained to templates for the current model)
    and ``general_instructions`` (the per-record, editable HTML that is what
    actually gets printed). Selecting a template copies its body into
    ``general_instructions`` via the onchange; the user then edits that copy on
    the record. At print time the report must call ``_get_pdf_print_body()``,
    which returns the record's own edited HTML (falling back to the template
    only when the record has no HTML at all).
    """

    _name = 'pdf.template.mixin'
    _description = 'PDF Template Selector Mixin'

    pdf_template_id = fields.Many2one(
        'pdf.template', string='PDF Template',
        domain="[('model_name', '=', _name)]",
        help='Master template used to seed this record as a PDF. Only '
             'templates configured for this model are listed.')

    general_instructions = fields.Html(
        string='General Instructions', sanitize=False,
        help='The HTML that is printed for this record. Selecting a PDF '
             'template copies its body here; edit it per record as needed.')

    # -----------------------------------------------------------------------
    # Template selection -> seed the editable record field
    # -----------------------------------------------------------------------

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.general_instructions = self._normalise_template_html(
                    rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        """Strip doctype/html/head/body wrappers so the fragment renders inline."""
        if not html:
            return html
        html = re.sub(r'(?is)<!doctype[^>]*>', '', html)
        html = re.sub(r'(?is)</?html[^>]*>', '', html)
        html = re.sub(r'(?is)<head\b.*?</head>', '', html)
        html = re.sub(r'(?is)</?body[^>]*>', '', html)
        return html.strip()

    # -----------------------------------------------------------------------
    # Print-time body selection  (the shared fix)
    # -----------------------------------------------------------------------

    def _get_pdf_print_body(self):
        """Return the HTML body to PRINT for this record.

        Precedence:
          1. The record's own ``general_instructions`` -- when a template is
             selected the onchange copies its body here and the user edits it
             per record, so this is the source of truth at print time.
          2. Fallback: the selected template's body, else the first active
             template for the model (lowest sequence), normalised the same way
             the onchange normalises it -- so records that were never opened or
             edited still print a sensible default.
          3. Empty string when nothing is configured.

        Report modules should call this instead of selecting content inline.
        """
        self.ensure_one()
        content = self.general_instructions or ''
        if content:
            return content
        template = self.pdf_template_id
        if not template:
            template = self.env['pdf.template'].search(
                [('model_name', '=', self._name)],
                order='sequence, name', limit=1)
        return self._normalise_template_html(template.body_html or '') or ''

    def _get_pdf_template_body(self):
        """Deprecated: kept for backwards compatibility.

        Historically this returned the TEMPLATE body first, which meant
        per-record edits to general_instructions were ignored at print time.
        It now delegates to _get_pdf_print_body() so old callers get the
        corrected behaviour.
        """
        return self._get_pdf_print_body()
