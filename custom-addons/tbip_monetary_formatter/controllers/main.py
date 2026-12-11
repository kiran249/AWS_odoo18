from odoo import http
from odoo.http import request


class MonetaryFormatterController(http.Controller):

    @http.route(
        "/monetary_formatter/get_default_format",
        type="json",
        auth="user",
    )
    def get_default_format(self):
        """Get the monetary format, scaling mode and decimal places."""
        currency = request.env.company.currency_id
        fmt = currency.monetary_format if currency else "default"
        decimal_places = currency.decimal_places if currency else 2
        scaling = request.env["ir.config_parameter"].sudo().get_param(
            "tbip_monetary_formatter.monetary_scaling", "fixed"
        )
        return {
            "format": fmt or "default",
            "scaling": scaling or "fixed",
            "decimal_places": decimal_places if decimal_places is not None else 2,
        }
