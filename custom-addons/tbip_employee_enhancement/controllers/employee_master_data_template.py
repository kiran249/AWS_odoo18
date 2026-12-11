from odoo import http
from odoo.http import request


class EmployeeTemplateController(http.Controller):

    @http.route(
        "/employee/template/download",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def download_employee_template(self, **kwargs):
        result = request.env["hr.employee"].action_download_employee_template()

        if not result or not result.get("url"):
            return request.not_found()

        return request.redirect(result["url"])