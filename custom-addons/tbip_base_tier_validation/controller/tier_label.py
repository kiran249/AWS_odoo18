from odoo import http
from odoo.http import request


class TierLabelController(http.Controller):

    @http.route('/tier/get_labels', type='json', auth='user')
    def get_labels(self, model, res_id):

        record = request.env[model].browse(int(res_id))
        record._compute_tier_labels()

        user = request.env.user
        reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
        tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id

        hold_label = (
            tier_def.hold_button_label
            if tier_def and tier_def.hold_button_label
            else "Hold"
        )

        return {
            "validate": record.validate_label,
            "reject": record.reject_label,
            "forward": record.forward_label,
            "return": record.return_label,
            "hold": hold_label,
        }