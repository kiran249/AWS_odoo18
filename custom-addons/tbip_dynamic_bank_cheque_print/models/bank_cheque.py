import base64

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import file_open
from odoo.tools.image import image_data_uri

from .cheque_attribute import ATTRIBUTE_SELECTION

# Positions are stored in pixels on a canvas that is always 800 px wide.
# Its height follows the cheque's real proportions (width x height in mm).
CANVAS_WIDTH_PX = 800

SAMPLE_VALUES = {
    'cheque_date': 'DD/MM/YYYY',
    'pay_to': 'Pay To',
    'amount_words1': 'Amount in Words line 1',
    'amount_words2': 'Amount in Words line 2',
    'amount_box': '0,000.00/-',
    'account_number': 'Account Number',
    'a_c_label': True,
}


class BankCheque(models.Model):
    _name = 'bank.cheque'
    _description = 'Cheque Design'

    name = fields.Char(required=True)
    cheque_image = fields.Binary(string='Cheque Image', attachment=True,
                                 help="Scan of a blank cheque, used to place the fields. Never printed.")
    font_size = fields.Float(string='Font Size (px)', default=14)
    words_line1_chars = fields.Integer(
        string='Amount in Words: Line 1 Length', default=60,
        help="Maximum characters on the first amount-in-words line; the rest goes to line 2.")

    # Cheque date: plain text, or one digit per printed box (DDMMYYYY / DDMMYY)
    date_style = fields.Selection([
        ('text', 'Text: DD/MM/YYYY'),
        ('boxes8', 'Boxes: D D M M Y Y Y Y (8 boxes)'),
        ('boxes6', 'Boxes: D D M M Y Y (6 boxes)'),
    ], string='Date Style', default='boxes8', required=True,
        help="Use a Boxes style when the cheque has one printed box per digit.")
    date_box_width_px = fields.Float(
        string='Date Box Width (px)', default=20.0,
        help="Width of one date box on the canvas (800 px wide). "
             "Place the Cheque Date field on the left edge of the first box.")

    # Physical cheque size -> PDF page size
    cheque_width_mm = fields.Integer(string='Cheque Width (mm)', default=200, required=True,
                                     help="Measure the real cheque leaf with a ruler.")
    cheque_height_mm = fields.Integer(string='Cheque Height (mm)', default=100, required=True)
    print_offset_x_mm = fields.Float(
        string='Print Offset Right (mm)', default=0.0,
        help="Shift every printed value to the right (negative = left) to compensate the printer feed.")
    print_offset_y_mm = fields.Float(
        string='Print Offset Down (mm)', default=0.0,
        help="Shift every printed value down (negative = up) to compensate the printer feed.")
    paperformat_id = fields.Many2one('report.paperformat', string='Paper Format', readonly=True, copy=False)

    cheque_attribute_ids = fields.One2many('cheque.attribute', 'cheque_id', string='Field Positions')
    journal_ids = fields.One2many('account.journal', 'cheque_design_id', string='Used by Journals')
    report_preview = fields.Html(string='Live Cheque Preview', sanitize=False,
                                 compute='_compute_report_preview', store=True)

    _sql_constraints = [
        ('cheque_size_positive', 'CHECK(cheque_width_mm > 0 AND cheque_height_mm > 0)',
         'Cheque width and height must be greater than zero.'),
    ]

    @api.constrains('cheque_width_mm', 'cheque_height_mm')
    def _check_cheque_size(self):
        for design in self:
            if not (50 <= design.cheque_width_mm <= 400 and 30 <= design.cheque_height_mm <= 300):
                raise ValidationError(_("Cheque size must be between 50-400 mm wide and 30-300 mm high."))

    @api.depends('cheque_image', 'font_size', 'cheque_width_mm', 'cheque_height_mm',
                 'date_style', 'date_box_width_px',
                 'cheque_attribute_ids.x1', 'cheque_attribute_ids.y1',
                 'cheque_attribute_ids.x2', 'cheque_attribute_ids.y2')
    def _compute_report_preview(self):
        for design in self:
            design.report_preview = design._render_cheque(design.get_sample_values(), show_background=True)

    # ------------------------------------------------------------------
    # CRUD: position lines + paper format always in sync
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        designs = super().create(vals_list)
        designs._ensure_attribute_lines()
        designs._sync_paperformat()
        return designs

    def write(self, vals):
        size_changed = {'cheque_width_mm', 'cheque_height_mm'} & set(vals)
        old_heights = {design.id: design.get_canvas_height_px() for design in self} if size_changed else {}
        res = super().write(vals)
        if size_changed:
            self._rescale_positions(old_heights)
        if {'name', 'cheque_width_mm', 'cheque_height_mm'} & set(vals):
            self._sync_paperformat()
        return res

    def _rescale_positions(self, old_heights):
        """The canvas is always 800 px wide; its height follows the cheque size and the
        cheque image is stretched to it. When the size changes, move every field vertically
        by the same ratio so it stays on the same spot of the image."""
        for design in self:
            old_h = old_heights.get(design.id)
            new_h = design.get_canvas_height_px()
            if not old_h or old_h == new_h:
                continue
            ratio = new_h / old_h
            for attr in design.cheque_attribute_ids:
                attr.write({'y1': round(attr.y1 * ratio), 'y2': round(attr.y2 * ratio)})

    def unlink(self):
        paperformats = self.paperformat_id
        res = super().unlink()
        paperformats.unlink()
        return res

    def _ensure_attribute_lines(self):
        for design in self:
            existing = set(design.cheque_attribute_ids.mapped('attribute_name'))
            missing = [{'cheque_id': design.id, 'attribute_name': key}
                       for key, _label in ATTRIBUTE_SELECTION if key not in existing]
            if missing:
                self.env['cheque.attribute'].create(missing)

    def _sync_paperformat(self):
        """One custom paper format per design: page = exact cheque size, no margins."""
        Paperformat = self.env['report.paperformat'].sudo()
        for design in self:
            vals = {
                'name': _("Cheque - %(name)s (%(w)s x %(h)s mm)",
                          name=design.name, w=design.cheque_width_mm, h=design.cheque_height_mm),
                'format': 'custom',
                'page_width': design.cheque_width_mm,
                'page_height': design.cheque_height_mm,
                'orientation': 'Portrait',
                'margin_top': 0,
                'margin_bottom': 0,
                'margin_left': 0,
                'margin_right': 0,
                'header_line': False,
                'header_spacing': 0,
                'dpi': 96,
                'disable_shrinking': True,
            }
            if design.paperformat_id:
                design.paperformat_id.sudo().write(vals)
            else:
                design.sudo().paperformat_id = Paperformat.create(vals)

    # ------------------------------------------------------------------
    # Rendering helpers (used by the QWeb templates)
    # ------------------------------------------------------------------
    def get_canvas_height_px(self):
        self.ensure_one()
        if self.cheque_width_mm and self.cheque_height_mm:
            return round(CANVAS_WIDTH_PX * self.cheque_height_mm / self.cheque_width_mm)
        return 400

    def _get_scale(self, pdf):
        """(scale, unit): canvas pixels -> CSS length. Screen = 1 px, PDF = real millimetres."""
        self.ensure_one()
        if pdf:
            return self.cheque_width_mm / CANVAS_WIDTH_PX, 'mm'
        return 1.0, 'px'

    def get_canvas_style(self, pdf=False):
        self.ensure_one()
        scale, unit = self._get_scale(pdf)
        font = (self.font_size or 14) * scale
        common = ("position: relative; overflow: hidden; border: 0; padding: 0; text-align: left; "
                  "font-family: Arial, Helvetica, sans-serif; line-height: 1.2; "
                  "font-size: %.3f%s;" % (font, unit))
        if pdf:
            return "%s width: %smm; height: %smm; margin: 0;" % (
                common, self.cheque_width_mm, self._get_pdf_body_height_mm())
        return "%s width: %spx; height: %spx; margin: 0 auto;" % (
            common, CANVAS_WIDTH_PX, self.get_canvas_height_px())

    def _get_pdf_body_height_mm(self):
        # a little less than the page so wkhtmltopdf never starts a 2nd page
        return max(self.cheque_height_mm - 2, 1)

    def get_pdf_page_css(self):
        """CSS for the cheque PDF: no margins, and the document can never be taller
        than one cheque (prevents the blank second page)."""
        self.ensure_one()
        return Markup(
            "html, body { height: %(h)smm !important; overflow: hidden !important; }\n"
            "html, body, body > .container, body > .container-fluid, main, #wrapwrap {"
            " margin: 0 !important; padding: 0 !important; width: auto !important;"
            " max-width: none !important; background: #fff; }"
        ) % {'h': self._get_pdf_body_height_mm()}

    # ------------------------------------------------------------------
    # Date
    # ------------------------------------------------------------------
    def format_cheque_date(self, date):
        """Date as printed: '05/10/2026' (text) or '05102026' / '051026' (one char per box)."""
        self.ensure_one()
        if not date:
            return ''
        if self.date_style == 'boxes8':
            return date.strftime('%d%m%Y')
        if self.date_style == 'boxes6':
            return date.strftime('%d%m%y')
        return date.strftime('%d/%m/%Y')

    def get_sample_values(self):
        self.ensure_one()
        sample_date = {'boxes8': 'DDMMYYYY', 'boxes6': 'DDMMYY'}.get(self.date_style, 'DD/MM/YYYY')
        return dict(SAMPLE_VALUES, cheque_date=sample_date)

    def is_date_boxed(self):
        self.ensure_one()
        return self.date_style in ('boxes8', 'boxes6')

    def get_date_box_style(self, index, pdf=False):
        """Date character number `index`, centred in its box. Each box is positioned on
        its own (not side by side), so pixel rounding never adds up across the 8 boxes."""
        self.ensure_one()
        scale, unit = self._get_scale(pdf)
        width = (self.date_box_width_px or 20) * scale
        return ("position: absolute; top: 0; text-align: center; left: %.3f%s; width: %.3f%s;"
                % (index * width, unit, width, unit))

    def get_date_block_style(self, pdf=False):
        """Container of the date boxes (sized so the field box covers all boxes)."""
        self.ensure_one()
        scale, unit = self._get_scale(pdf)
        count = 6 if self.date_style == 'boxes6' else 8
        return ("display: inline-block; position: relative; height: 1.2em; width: %.3f%s;"
                % (count * (self.date_box_width_px or 20) * scale, unit))

    def get_background_style(self):
        self.ensure_one()
        return ("position: absolute; top: 0; left: 0; border: 0; width: %spx; height: %spx;"
                % (CANVAS_WIDTH_PX, self.get_canvas_height_px()))

    def get_image_src(self):
        self.ensure_one()
        return image_data_uri(self.cheque_image) if self.cheque_image else ''

    @api.model
    def get_ac_label_src(self):
        with file_open('tbip_dynamic_bank_cheque_print/static/src/img/accountpay.png', 'rb') as f:
            return 'data:image/png;base64,' + base64.b64encode(f.read()).decode()

    def _render_cheque(self, values, show_background=False, pdf=False):
        """Render the cheque canvas for this design."""
        self.ensure_one()
        return self.env['ir.qweb']._render('tbip_dynamic_bank_cheque_print.cheque_body', {
            'design': self,
            'values': values,
            'show_background': show_background and not pdf,
            'pdf': pdf,
            'ac_label_src': self.get_ac_label_src(),
        })

    def action_configure_attributes(self):
        """Drag & drop popup."""
        self.ensure_one()
        self._ensure_attribute_lines()
        return {
            'type': 'ir.actions.client',
            'tag': 'cheque.configure.popup',
            'params': {'cheque_id': self.id},
        }