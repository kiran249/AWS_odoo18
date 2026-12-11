from odoo import fields, models

# Fields printed in normal weight
NORMAL_WEIGHT_FIELDS = ('amount_words1', 'amount_words2')
# Printed width of the A/C Pay stamp, in canvas pixels
AC_LABEL_WIDTH_PX = 100

ATTRIBUTE_SELECTION = [
    ('cheque_date', 'Cheque Date'),
    ('pay_to', 'Pay To'),
    ('amount_words1', 'Amount In Words Line1'),
    ('amount_words2', 'Amount In Words Line2'),
    ('amount_box', 'Amount Box'),
    ('account_number', 'Account Number'),
    ('a_c_label', 'A/C Label'),
]


class ChequeAttribute(models.Model):
    _name = 'cheque.attribute'
    _description = 'Cheque Field Position'
    _order = 'cheque_id, id'
    _rec_name = 'attribute_name'

    cheque_id = fields.Many2one('bank.cheque', string='Cheque Design', required=True, ondelete='cascade')
    attribute_name = fields.Selection(ATTRIBUTE_SELECTION, string='Field', required=True)
    x1 = fields.Integer('X1', help="Left edge of the text in pixels (the canvas is 800 px wide).")
    y1 = fields.Integer('Y1', help="Top edge of the text in pixels.")
    x2 = fields.Integer('X2', help="Right edge (information only).")
    y2 = fields.Integer('Y2', help="Bottom edge (information only).")

    def get_style(self, pdf=False):
        """Inline CSS for this field: pixels on screen, real millimetres in the PDF."""
        self.ensure_one()
        design = self.cheque_id
        scale, unit = design._get_scale(pdf)
        off_x = design.print_offset_x_mm if pdf else 0.0
        off_y = design.print_offset_y_mm if pdf else 0.0
        style = "position: absolute; white-space: nowrap; left: %.3f%s; top: %.3f%s;" % (
            self.x1 * scale + off_x, unit, self.y1 * scale + off_y, unit)
        if self.attribute_name == 'a_c_label':
            return style + " height: auto; border: 0; width: %.3f%s;" % (AC_LABEL_WIDTH_PX * scale, unit)
        if self.attribute_name not in NORMAL_WEIGHT_FIELDS:
            style += " font-weight: bold;"
        return style
