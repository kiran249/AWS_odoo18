# -*- coding: utf-8 -*-
import json

from werkzeug.exceptions import InternalServerError

from odoo import http
from odoo.http import content_disposition, request, serialize_exception
from odoo.tools import html_escape


class BudgetDistributionReportController(http.Controller):

    @http.route("/tbip_budget_distribution_report/xlsx", type="http",
                auth="user", methods=["POST"])
    def export_xlsx(self, options="{}", print_options="{}", **kw):
        try:
            content, filename = request.env["tbip.budget.distribution.report"].get_xlsx_report(
                json.loads(options), json.loads(print_options)
            )
            return request.make_response(content, headers=[
                ("Content-Type",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("Content-Disposition", content_disposition(filename)),
            ])
        except Exception as e:
            # same error handling as tbip_account_parent -> Odoo error dialog
            error = {"code": 200, "message": "Odoo Server Error", "data": serialize_exception(e)}
            res = request.make_response(html_escape(json.dumps(error)))
            raise InternalServerError(response=res) from e
