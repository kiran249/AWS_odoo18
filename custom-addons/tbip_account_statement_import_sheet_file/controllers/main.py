from odoo import http
from odoo.http import content_disposition, request
from odoo.tools import file_open

SAMPLE_PATH = "tbip_account_statement_import_sheet_file/static/sample/Laos_Bank_statement.xlsx"
SAMPLE_NAME = "Laos_Bank_statement.xlsx"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class StatementSampleController(http.Controller):
    @http.route("/tbip_account_statement_import_sheet_file/sample", type="http", auth="user")
    def download_sample(self, **kwargs):
        if not request.env.user.has_group("account.group_account_user"):
            return request.not_found()
        with file_open(SAMPLE_PATH, "rb") as f:
            data = f.read()
        return request.make_response(
            data,
            headers=[
                ("Content-Type", XLSX_MIME),
                ("Content-Length", len(data)),
                ("Content-Disposition", content_disposition(SAMPLE_NAME)),
            ],
        )