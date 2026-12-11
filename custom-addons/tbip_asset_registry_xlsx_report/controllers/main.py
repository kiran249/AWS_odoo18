# -*- coding: utf-8 -*-
import json

from werkzeug.exceptions import InternalServerError, NotFound

from odoo import http
from odoo.http import content_disposition, request, serialize_exception
from odoo.tools import html_escape


class AssetRegistryXlsxReportController(http.Controller):

    @http.route("/tbip_asset_registry_xlsx_report/xlsx/<int:wizard_id>",
                type="http", auth="user", methods=["GET"])
    def export_xlsx(self, wizard_id, **kw):
        # transient records are only readable by their creator, and the
        # asset search runs with the user's access rights / record rules
        wizard = request.env["tbip.asset.registry.report.wizard"].browse(wizard_id).exists()
        if not wizard:
            raise NotFound()
        try:
            content, filename = wizard._generate_xlsx_report()
            return request.make_response(content, headers=[
                ("Content-Type",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("Content-Disposition", content_disposition(filename)),
            ])
        except Exception as e:
            # same error handling as tbip_budget_statement_report
            error = {"code": 200, "message": "Odoo Server Error", "data": serialize_exception(e)}
            res = request.make_response(html_escape(json.dumps(error)))
            raise InternalServerError(response=res) from e
