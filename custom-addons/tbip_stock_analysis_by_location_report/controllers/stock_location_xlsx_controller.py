import json

from odoo import http
from odoo.http import content_disposition, request
from odoo.tools import html_escape


class StockLocationXlsxReport(http.Controller):
    """Download route for the Stock Location XLSX report."""

    @http.route('/tbip_stock_location_report/xlsx', type='http', auth='user',
                methods=['POST'], csrf=False)
    def get_report_xlsx(self, model, options, output_format, report_name, **kw):
        report_obj = request.env[model].with_user(request.session.uid)
        options = json.loads(options)
        try:
            if output_format == 'xlsx':
                response = request.make_response(
                    None,
                    headers=[
                        ('Content-Type', 'application/vnd.ms-excel'),
                        ('Content-Disposition',
                         content_disposition(report_name + '.xlsx')),
                    ],
                )
                report_obj.get_xlsx_report(options, response)
                return response
        except Exception as e:
            error = {
                'code': 200,
                'message': 'Odoo Server Error',
                'data': http.serialize_exception(e),
            }
            return request.make_response(html_escape(json.dumps(error)))
