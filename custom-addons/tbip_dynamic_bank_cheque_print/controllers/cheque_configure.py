from odoo import http
from odoo.http import request



class ChequeConfigureController(http.Controller):

    @http.route('/cheque/configure_attributes', type='http', auth='user')
    def configure_attributes_page(self, cheque_id=None, **kwargs):
        design = request.env['bank.cheque'].browse(int(cheque_id or 0)).exists()
        if not design:
            return request.not_found()
        design._ensure_attribute_lines()
        labels = dict(
            request.env['cheque.attribute']._fields['attribute_name']
            ._description_selection(request.env)
        )
        return request.render('tbip_dynamic_bank_cheque_print.cheque_configure_template', {
            'design': design,
            'attributes': design.cheque_attribute_ids,
            'labels': labels,
            'samples': design.get_sample_values(),
            'ac_label_src': design.get_ac_label_src(),
        })

    @http.route('/cheque/save_positions', type='json', auth='user')
    def save_positions(self, positions):
        """Save every field placed in the popup in one go."""
        Attribute = request.env['cheque.attribute']
        for pos in positions or []:
            attribute = Attribute.browse(int(pos['id'])).exists()
            if attribute:
                attribute.write({
                    'x1': int(pos['x1']), 'y1': int(pos['y1']),
                    'x2': int(pos['x2']), 'y2': int(pos['y2']),
                })
        return {'status': 'success'}