import io
from datetime import datetime

import xlsxwriter

from odoo import _, api, models

# Colours / formats of the reference GST reports (ults_hsn_report and
# ults_ledger_report, Odoo 16).
HSN_BLUE = '#10B0E5'
LEDGER_YELLOW = '#FFFFCC'
AMOUNT_FORMAT = '#,##0.00'
DATE_FORMAT = 'dd/mm/yyyy'
DATETIME_FORMAT = 'dd/mm/yyyy hh:mm'
FONT_SIZE = 11


class ApprovalHistoryReportXlsx(models.AbstractModel):
    _name = 'approval.history.report.xlsx'
    _description = 'Approval History Report XLSX'

    # ------------------------------------------------------------------
    # Formats
    # ------------------------------------------------------------------

    def _define_formats(self, workbook):
        base = {'valign': 'vcenter', 'border': 1, 'font_size': FONT_SIZE}

        def fmt(**kwargs):
            values = dict(base)
            values.update(kwargs)
            return workbook.add_format(values)

        return {
            # ults_hsn_report
            'center_heading': workbook.add_format({
                'bold': True, 'align': 'center', 'valign': 'vcenter',
                'font_size': 14, 'bg_color': HSN_BLUE,
            }),
            'subhead': workbook.add_format({
                'bold': True, 'align': 'center', 'valign': 'vcenter',
                'font_size': 12, 'bg_color': HSN_BLUE,
            }),
            'section': fmt(bold=True, align='left', font_size=12,
                           bg_color=HSN_BLUE),
            'info': workbook.add_format({
                'align': 'center', 'valign': 'vcenter', 'text_wrap': True,
                'font_size': FONT_SIZE,
            }),
            'head': fmt(bold=True, align='center', bg_color=HSN_BLUE,
                        text_wrap=True),
            'sky_blue': workbook.add_format({'bg_color': HSN_BLUE, 'border': 1}),
            'text': fmt(align='left', text_wrap=True, valign='top'),
            'center': fmt(align='center', valign='top'),
            'num': fmt(align='right', valign='top', num_format=AMOUNT_FORMAT),
            'int': fmt(align='center', valign='top', num_format='0'),
            'date': fmt(align='center', valign='top', num_format=DATE_FORMAT),
            'datetime': fmt(align='center', valign='top',
                            num_format=DATETIME_FORMAT),
            'total_label': fmt(bold=True, align='right', bg_color=HSN_BLUE),
            'total_num': fmt(bold=True, align='right', bg_color=HSN_BLUE,
                             num_format=AMOUNT_FORMAT),
            # ults_ledger_report (account_financial_report formats)
            'format_bold': workbook.add_format({
                'bold': True, 'font_size': FONT_SIZE,
            }),
            'format_title': workbook.add_format({
                'bold': True, 'font_size': 14,
            }),
            'format_left': workbook.add_format({
                'align': 'left', 'valign': 'top', 'text_wrap': True,
                'font_size': FONT_SIZE,
            }),
            'format_group_title': workbook.add_format({
                'bold': True, 'font_size': 12, 'bottom': 1,
            }),
            'format_label': workbook.add_format({
                'bold': True, 'border': True, 'bg_color': LEDGER_YELLOW,
                'valign': 'top', 'text_wrap': True, 'font_size': FONT_SIZE,
            }),
            'format_value': workbook.add_format({
                'border': True, 'valign': 'top', 'text_wrap': True,
                'font_size': FONT_SIZE,
            }),
            'format_header_left': workbook.add_format({
                'bold': True, 'border': True, 'bg_color': LEDGER_YELLOW,
                'font_size': FONT_SIZE,
            }),
            'format_header_center': workbook.add_format({
                'bold': True, 'align': 'center', 'valign': 'vcenter',
                'border': True, 'bg_color': LEDGER_YELLOW, 'text_wrap': True,
                'font_size': FONT_SIZE,
            }),
            'format_header_right': workbook.add_format({
                'bold': True, 'align': 'right', 'border': True,
                'bg_color': LEDGER_YELLOW, 'font_size': FONT_SIZE,
            }),
            'format_header_amount': workbook.add_format({
                'bold': True, 'align': 'right', 'border': True,
                'bg_color': LEDGER_YELLOW, 'num_format': AMOUNT_FORMAT,
                'font_size': FONT_SIZE,
            }),
        }

    # ------------------------------------------------------------------
    # Columns
    # ------------------------------------------------------------------

    @api.model
    def _doc_getter(self, key):
        return lambda r: r['doc'].get(key, '')

    @api.model
    def _insert_column_after(self, columns, after_header, column):
        """Insert `column` after the column titled `after_header` (at the
        end when there is none). Used by the bridge modules."""
        for index, existing in enumerate(columns):
            if existing[0] == after_header:
                columns.insert(index + 1, column)
                return columns

        columns.append(column)
        return columns

    def _get_detail_columns(self, values):
        """(header, width, value getter, format key) of the detail sheet.

        Date columns show the time as well when the source is a datetime
        (DD/MM/YYYY HH:MM); there is no separate time column. The bridge
        modules add their own columns (e.g. Payment Status); the reference
        columns follow the wizard's reference keys.
        """
        doc = self._doc_getter

        return [
            (_('Sl No'), 7, lambda r: r['line_no'], 'int'),
            (_('Document Type'), 18, doc('document_type_label'), 'text'),
            (_('Document Number'), 24, doc('name'), 'text'),
            (_('Reference'), 18, doc('reference'), 'text'),
            (_('Referenced Model'), 20, doc('model_label'), 'text'),
            (_('Document Date'), 17, doc('document_date'), 'date'),
            (_('Organization'), 32, doc('organization'), 'text'),
            (_('Vendor / Partner'), 28, doc('partner'), 'text'),
            (_('Journal'), 22, doc('journal'), 'text'),
            (_('Company'), 20, doc('company'), 'text'),
            (_('Currency'), 10, lambda r: r['doc']['currency'].name
             if r['doc']['currency'] else '', 'center'),
            # Amount only when the document has one (blank, not 0.00).
            (_('Amount'), 16, lambda r: r['doc']['amount'] or '', 'num'),
            (_('Document Status'), 18, doc('state'), 'text'),
            (_('Sub Status'), 22, doc('sub_status'), 'text'),
            (_('Document Approval Status'), 18, doc('validation_status_label'), 'text'),
            (_('Tier Definition'), 30, lambda r: r['definition'] or r['action'], 'text'),
            (_('Approval Level'), 10, lambda r: r['level'] or '', 'int'),
            (_('Approval Status'), 20, lambda r: r['status_label'], 'text'),
            (_('Requested By'), 20, lambda r: r['requested_by'], 'text'),
            (_('Assigned To'), 22, lambda r: r['assigned_to'], 'text'),
            (_('Approval Performed By'), 22, lambda r: r['done_by'], 'text'),
            (_('Approval Date'), 17, lambda r: r['approval_dt'], 'date'),
            (_('Pending Since'), 17, lambda r: r.get('pending_since'), 'date'),
            (_('Committed Date'), 17, lambda r: r['committed_dt'], 'date'),
            (_('Verification Date'), 17, lambda r: r['verification_dt'], 'date'),
            (_('Approval Comments / Remarks'), 60, lambda r: r['comment'], 'text'),
        ] + [
            (label, 24, doc('%s_ref' % key), 'text')
            for key, label in values.get('reference_columns', [])
        ]

    def _get_grouped_columns(self):
        """Approval line columns of the grouped (ledger style) sheet."""
        return [
            (_('Sl No'), 7, lambda r: r['line_no'], 'int'),
            (_('Tier Definition'), 30, lambda r: r['definition'] or r['action'], 'text'),
            (_('Level'), 8, lambda r: r['level'] or '', 'int'),
            (_('Approval Status'), 20, lambda r: r['status_label'], 'text'),
            (_('Requested By'), 20, lambda r: r['requested_by'], 'text'),
            (_('Assigned To'), 22, lambda r: r['assigned_to'], 'text'),
            (_('Performed By'), 22, lambda r: r['done_by'], 'text'),
            (_('Approval Date'), 17, lambda r: r['approval_dt'], 'date'),
            (_('Committed Date'), 17, lambda r: r['committed_dt'], 'date'),
            (_('Verification Date'), 17, lambda r: r['verification_dt'], 'date'),
            (_('Comments / Remarks'), 60, lambda r: r['comment'], 'text'),
        ]

    # ------------------------------------------------------------------
    # Writers
    # ------------------------------------------------------------------

    def _write_cell(self, sheet, row, col, value, format_key, formats):
        if format_key == 'date':
            if not value:
                sheet.write_blank(row, col, None, formats['date'])
            elif isinstance(value, datetime):
                sheet.write_datetime(row, col, value, formats['datetime'])
            else:
                sheet.write_datetime(row, col, value, formats['date'])
        elif format_key in ('num', 'int'):
            if value in (False, None, ''):
                sheet.write_blank(row, col, None, formats[format_key])
            else:
                sheet.write_number(row, col, value, formats[format_key])
        else:
            sheet.write_string(row, col, str(value or ''), formats[format_key])

    def _info_line(self, values):
        parts = [
            '%s: %s' % (_('Generated By'), values['generated_by']),
            '%s: %s' % (
                _('Generated On'), values['fmt_date'](values['generated_on'])
            ),
        ]
        parts += ['%s: %s' % (label, value)
                  for label, value in values['filter_summary']]
        return '   |   '.join(parts)

    def _write_detail_sheet(self, workbook, formats, values):
        """Flat sheet, one row per approval line (ults_hsn_report layout)."""
        sheet = workbook.add_worksheet(_('Approval History'))
        columns = self._get_detail_columns(values)
        last_col = len(columns) - 1

        for col, (_header, width, _getter, _fmt) in enumerate(columns):
            sheet.set_column(col, col, width)

        # Sky blue bands (rows 4, 5 and the column header row 7).
        for row in (3, 4, 6):
            for col in range(0, last_col + 1):
                sheet.write_blank(row, col, None, formats['sky_blue'])

        sheet.set_row(0, 26)
        sheet.set_row(1, 20)
        sheet.set_row(2, 34)
        sheet.merge_range(0, 0, 0, last_col, values['title'],
                          formats['center_heading'])
        sheet.merge_range(
            1, 0, 1, last_col,
            '%s %s %s %s (%s)' % (
                _('From'), values['fmt_date'](values['date_from']),
                _('To'), values['fmt_date'](values['date_to']),
                values['date_basis_label'],
            ),
            formats['subhead'],
        )
        sheet.merge_range(2, 0, 2, last_col, self._info_line(values),
                          formats['info'])

        # Summary block: headers merged over rows 4-5, values on row 6.
        summary = [
            (_('No. of Documents'), values['total_documents'], 'int'),
            (_('No. of Lines'), values['total_lines'], 'int'),
            (_('Requested for Approval'), values['total_requested'], 'int'),
            (_('Approved'), values['total_approved'], 'int'),
            (_('Rejected'), values['total_rejected'], 'int'),
            (_('Outstanding'), values['total_outstanding'], 'int'),
        ]
        # Total Amount per currency: hidden.
        # summary += [
        #     ('%s (%s)' % (_('Total Amount'), total['currency'].name),
        #      total['amount'], 'num')
        #     for total in values['currency_totals']
        # ]

        for offset, (label, value, format_key) in enumerate(summary):
            col = 1 + offset * 2

            if col + 1 > last_col:
                break

            sheet.merge_range(3, col, 4, col + 1, label, formats['head'])
            sheet.merge_range(5, col, 5, col + 1, value, formats[format_key])

        sheet.set_row(6, 36)
        sheet.write_row(6, 0, [c[0] for c in columns], formats['head'])

        # Rows follow the report order: by document type, Sl No restarting
        # from 1 for each type.
        row = 7
        for section in values['sections']:
            for group in section['groups']:
                for line in group['lines']:
                    for col, (_h, _w, getter, format_key) in enumerate(columns):
                        self._write_cell(sheet, row, col, getter(line),
                                         format_key, formats)
                    row += 1

        # Totals per currency: hidden.
        # amount_col = [c[0] for c in columns].index(_('Amount'))
        # for total in values['currency_totals']:
        #     sheet.merge_range(
        #         row, 0, row, amount_col - 1,
        #         '%s (%s) - %s %s' % (
        #             _('Total'), total['currency'].name,
        #             total['count'], _('Document(s)'),
        #         ),
        #         formats['total_label'],
        #     )
        #     sheet.write_number(row, amount_col, total['amount'],
        #                        formats['total_num'])
        #     for col in range(amount_col + 1, last_col + 1):
        #         sheet.write_blank(row, col, None, formats['total_label'])
        #     row += 1

        sheet.freeze_panes(7, 3)
        if values['rows']:
            sheet.autofilter(6, 0, 6 + len(values['rows']), last_col)
        sheet.set_landscape()
        sheet.set_paper(9)
        sheet.fit_to_pages(1, 0)
        sheet.repeat_rows(6)

    def _write_grouped_sheet(self, workbook, formats, values):
        """Lines grouped by document type and document
        (ults_ledger_report layout)."""
        sheet = workbook.add_worksheet(_('History by Document'))
        columns = self._get_grouped_columns()
        last_col = len(columns) - 1

        for col, (_header, width, _getter, _fmt) in enumerate(columns):
            sheet.set_column(col, col, width)

        row = 0
        sheet.set_row(row, 22)
        sheet.merge_range(row, 0, row, last_col, values['title'],
                          formats['format_title'])
        row += 2

        filters = [
            (_('Period'), '%s: %s   %s: %s' % (
                _('From'), values['fmt_date'](values['date_from']),
                _('To'), values['fmt_date'](values['date_to']),
            )),
        ] + values['filter_summary'] + [
            (_('Generated By'), values['generated_by']),
        ]

        for label, value in filters:
            sheet.merge_range(row, 1, row, 2, label,
                              formats['format_header_left'])
            sheet.merge_range(row, 3, row, 6, value or '',
                              formats['format_left'])
            row += 1
        row += 1

        # Detail grid: two label / value pairs per row.
        pair_cols = [(0, 1, 2, 4), (5, 6, 7, last_col)]

        for section in values['sections']:
            sheet.set_row(row, 22)
            sheet.merge_range(
                row, 0, row, last_col,
                '%s  (%s %s)' % (
                    section['label'], len(section['groups']),
                    _('Document(s)'),
                ),
                formats['section'],
            )
            row += 2

            for group in section['groups']:
                doc = group['doc']
                title = '%s. %s' % (group['doc_no'], doc['name'])
                if doc['reference']:
                    title += '  (%s)' % doc['reference']
                sheet.set_row(row, 20)
                sheet.merge_range(row, 0, row, last_col, title,
                                  formats['format_group_title'])
                row += 1

                details = doc['details']
                for index in range(0, len(details), len(pair_cols)):
                    for (label, value), (l1, l2, v1, v2) in zip(
                        details[index:index + len(pair_cols)], pair_cols,
                    ):
                        sheet.merge_range(row, l1, row, l2, label,
                                          formats['format_label'])
                        sheet.merge_range(row, v1, row, v2, value,
                                          formats['format_value'])
                    row += 1

                sheet.set_row(row, 32)
                for col, (header, _w, _g, _f) in enumerate(columns):
                    sheet.write(row, col, header,
                                formats['format_header_center'])
                row += 1

                for line in group['lines']:
                    for col, (_h, _w, getter, format_key) in enumerate(columns):
                        self._write_cell(sheet, row, col, getter(line),
                                         format_key, formats)
                    row += 1

                # Document amount line: only when the document has one.
                if doc['amount']:
                    sheet.merge_range(
                        row, 0, row, last_col - 1,
                        '%s (%s)' % (
                            _('Document Amount'),
                            doc['currency'].name if doc['currency'] else '',
                        ),
                        formats['format_header_right'],
                    )
                    sheet.write_number(row, last_col, doc['amount'],
                                       formats['format_header_amount'])
                    row += 1
                row += 1

        # Grand total per currency: hidden.
        # for total in values['currency_totals']:
        #     sheet.merge_range(
        #         row, 0, row, last_col - 1,
        #         '%s (%s) - %s %s' % (
        #             _('Grand Total'), total['currency'].name,
        #             total['count'], _('Document(s)'),
        #         ),
        #         formats['format_header_right'],
        #     )
        #     sheet.write_number(row, last_col, total['amount'],
        #                        formats['format_header_amount'])
        #     row += 1

        row += 1
        sheet.merge_range(
            row, 0, row, last_col,
            '%s: %s' % (_('Generated By'), values['generated_by']),
            formats['format_bold'],
        )

        sheet.set_landscape()
        sheet.set_paper(9)
        sheet.fit_to_pages(1, 0)

    @api.model
    def generate_xlsx(self, values):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        formats = self._define_formats(workbook)

        self._write_detail_sheet(workbook, formats, values)
        self._write_grouped_sheet(workbook, formats, values)

        workbook.close()
        output.seek(0)

        return output.read()
