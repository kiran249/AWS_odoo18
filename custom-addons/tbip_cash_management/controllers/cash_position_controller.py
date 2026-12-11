import io

import xlsxwriter

from odoo import http
from odoo.http import request


class CashPositionController(http.Controller):

    @http.route('/cash_position/export_xlsx', type='http', auth='user')
    def export_xlsx(self, journal_id=None, segment1_id=None, **kwargs):
        journal_id = int(journal_id) if journal_id else False
        segment1_id = int(segment1_id) if segment1_id else False

        data = request.env['cash.position.wizard'].get_dashboard_data(journal_id,segment1_id)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Cash Position')

        title_fmt = workbook.add_format({'bold': True, 'font_size': 14})
        subtitle_fmt = workbook.add_format({'italic': True, 'font_color': '#6c757d'})
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#f1f1f1', 'border': 1,
        })
        group_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#e9ecef', 'border': 1,
        })
        total_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#343a40', 'font_color': 'white', 'border': 1,
        })
        total_money_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#343a40', 'font_color': 'white', 'border': 1,
            'num_format': '#,##0.00',
        })
        money_fmt = workbook.add_format({'num_format': '#,##0.00', 'border': 1})
        cell_fmt = workbook.add_format({'border': 1})

        headers = [
            'Account Holding Entity', 'Account Name', 'Account Number',
            'Account Type', 'Bank', 'Bank Branch',
            'Balance Per Ledger', 'Balance Per Bank', 'Bank Balance Timestamp',
        ]

        sheet.write(0, 0, 'Cash Position Dashboard', title_fmt)
        subtitle_parts = ['Balance as of: %s' % (data.get('as_of_date') or '')]
        if data.get('bank_name'):
            subtitle_parts.append('Bank: %s' % data['bank_name'])
        if data.get('entity_name'):
            subtitle_parts.append('Entity: %s' % data['entity_name'])
        sheet.write(1, 0, ' | '.join(subtitle_parts), subtitle_fmt)

        row = 3
        for col, label in enumerate(headers):
            sheet.write(row, col, label, header_fmt)
        row += 1

        def write_account_row(r, acc):
            sheet.write(r, 0, acc['entity'], cell_fmt)
            sheet.write(r, 1, acc['account_name'], cell_fmt)
            sheet.write(r, 2, acc['account_number'], cell_fmt)
            sheet.write(r, 3, acc['account_type'], cell_fmt)
            sheet.write(r, 4, acc['bank_name'], cell_fmt)
            sheet.write(r, 5, acc['branch'], cell_fmt)
            sheet.write(r, 6, acc['ledger_balance'], money_fmt)
            bank_bal = acc['bank_balance']
            sheet.write(r, 7, bank_bal if bank_bal is not None else '—', cell_fmt)
            sheet.write(r, 8, acc['timestamp'] or '—', cell_fmt)

        if data['grouped']:
            for group in data['groups']:
                sheet.merge_range(row, 0, row, 5,
                                   '%s (%d accounts)' % (group['journal_name'], len(group['accounts'])),
                                   group_fmt)
                sheet.write(row, 6, group['subtotal'], group_fmt)
                sheet.merge_range(row, 7, row, 8, '', group_fmt)
                row += 1
                for acc in group['accounts']:
                    write_account_row(row, acc)
                    row += 1
        else:
            for acc in data['rows']:
                write_account_row(row, acc)
                row += 1

        sheet.merge_range(row, 0, row, 5, 'Total Cash Position', total_fmt)
        sheet.write(row, 6, data['grand_total'], total_money_fmt)
        sheet.merge_range(row, 7, row, 8, '', total_fmt)

        widths = [24, 30, 18, 18, 20, 16, 20, 20, 22]
        for col, w in enumerate(widths):
            sheet.set_column(col, col, w)

        workbook.close()
        output.seek(0)

        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type',
                 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Cash_Position.xlsx"'),
            ],
        )