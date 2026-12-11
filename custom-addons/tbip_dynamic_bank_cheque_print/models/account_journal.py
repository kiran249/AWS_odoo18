from odoo import _, fields, models
from odoo.exceptions import UserError


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    # Mapping journal <-> tbip chequebooks (cheque.book.bank_account_id)
    cheque_bank_account_id = fields.Many2one(
        'res.partner.bank', string='Cheque Bank Account',
        domain="[('partner_id', '=', company_partner_id)]",
        help="Only chequebooks purchased for this bank account can be used on payments of this journal.")

    # Cheque design, edited from the journal's "Cheque Design" tab
    cheque_design_id = fields.Many2one('bank.cheque', string='Cheque Design', copy=False)
    cheque_image = fields.Binary(related='cheque_design_id.cheque_image', readonly=False)
    cheque_font_size = fields.Float(related='cheque_design_id.font_size', readonly=False)
    cheque_words_line1_chars = fields.Integer(related='cheque_design_id.words_line1_chars', readonly=False)
    cheque_date_style = fields.Selection(related='cheque_design_id.date_style', readonly=False)
    cheque_date_box_width_px = fields.Float(related='cheque_design_id.date_box_width_px', readonly=False)
    cheque_width_mm = fields.Integer(related='cheque_design_id.cheque_width_mm', readonly=False)
    cheque_height_mm = fields.Integer(related='cheque_design_id.cheque_height_mm', readonly=False)
    cheque_print_offset_x_mm = fields.Float(related='cheque_design_id.print_offset_x_mm', readonly=False)
    cheque_print_offset_y_mm = fields.Float(related='cheque_design_id.print_offset_y_mm', readonly=False)
    cheque_attribute_ids = fields.One2many(related='cheque_design_id.cheque_attribute_ids')
    cheque_report_preview = fields.Html(related='cheque_design_id.report_preview')

    def action_create_cheque_design(self):
        for journal in self:
            if not journal.cheque_design_id:
                journal.cheque_design_id = self.env['bank.cheque'].create({
                    'name': _("%s Cheque", journal.name),
                })
        return True

    def _check_cheque_design_ready(self):
        self.ensure_one()
        if not self.cheque_design_id:
            raise UserError(_("Create or select a Cheque Design first."))
        if not self.cheque_design_id.cheque_image:
            raise UserError(_("Upload the Cheque Image and save the journal first."))

    def action_configure_cheque_positions(self):
        self._check_cheque_design_ready()
        return self.cheque_design_id.action_configure_attributes()

    def action_edit_cheque_positions(self):
        self._check_cheque_design_ready()
        self.cheque_design_id._ensure_attribute_lines()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Cheque Positions"),
            'res_model': 'bank.cheque',
            'res_id': self.cheque_design_id.id,
            'view_mode': 'form',
            'views': [(self.env.ref('tbip_dynamic_bank_cheque_print.view_bank_cheque_positions_form').id, 'form')],
            'target': 'new',
        }