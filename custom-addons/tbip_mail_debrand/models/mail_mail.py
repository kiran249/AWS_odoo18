# Copyright 2019 O4SB - Graeme Gellatly
# Copyright 2019 Tecnativa - Ernesto Tejeda
# Copyright 2020 Onestein - Andrea Stirpe
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, models


class MailMail(models.AbstractModel):
    _inherit = "mail.mail"

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("body_html"):
                vals["body_html"] = self.env["mail.render.mixin"].remove_href_odoo(
                    vals["body_html"], to_keep=vals.get("body")
                )
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("body_html"):
            vals["body_html"] = self.env["mail.render.mixin"].remove_href_odoo(
                vals["body_html"], to_keep=vals.get("body", self.body)
            )
        return super().write(vals)

    def _prepare_outgoing_body(self):
        body_html = super()._prepare_outgoing_body()
        return self.env["mail.render.mixin"].remove_href_odoo(
            body_html or "", to_keep=self.body
        )