import base64
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class PaymentReleaseReportWizard(models.TransientModel):
    _name = 'payment.release.report.wizard'
    _description = 'Payment Release Report'

    report_type = fields.Selection([
        ('treasury_bank_period', 'Treasurywise'),
        ('bank', 'Bankwise'),
        ('by_mode', 'Payment by Mode (Daily / Monthly)'),
    ], string="Report", required=True, default='treasury_bank_period')

    period_granularity = fields.Selection([
        ('day', 'Daily'),
        ('month', 'Monthly'),
    ], string="Group By", default='month')

    date_from = fields.Date(string="From", required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string="To", required=True, default=fields.Date.context_today)

    treasury_type = fields.Selection([
        ('central_treasury', 'State Treasury'),
        ('provincial_treasury', 'Provincial Treasury'),
        ('district_treasury', 'District Treasury'),
        ('self_processing', 'Self Processing'),
    ], string="Treasury Type")

    journal_ids = fields.Many2many('account.journal', string="Banks",
                                   domain="[('type', 'in', ('bank', 'cash'))]")

    report_file = fields.Binary(string="Report")
    report_filename = fields.Char()

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError(_("'From' date cannot be after 'To' date."))

    def _report_domain(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("'From' date cannot be after 'To' date."))
        domain = [
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('state', '=', 'approved'),          # <-- "released" definition, confirm
        ]
        if self.treasury_type:
            domain.append(('treasury_type', '=', self.treasury_type))
        if self.journal_ids:
            domain.append(('treasury_bank_id', 'in', self.journal_ids.ids))
        return domain

    def _get_report_data(self):
        """Grouped structure the template renders."""
        self.ensure_one()
        orders = self.env['payment.order'].search(
            self._report_domain(), order='treasury_type, treasury_bank_id, date')
        t_labels = dict(self.env['payment.order']._fields['treasury_type']
                        ._description_selection(self.env))

        def row(o):
            return {'name': o.name, 'date': o.date,
                    'bank': o.treasury_bank_id.display_name or '',
                    'amount': o.total_amount}

        # --- Payment by Mode (Daily / Monthly) ---
        if self.report_type == 'by_mode':
            gran = self.period_granularity or 'month'

            def period_key(d):
                return d.strftime('%d-%m-%Y') if gran == 'day' else d.strftime('%b %Y')

            tree = {}
            for o in orders:
                m = o.payment_mode.display_name or _('Unspecified')
                per = period_key(o.date) if o.date else ''
                tree.setdefault(m, {}).setdefault(per, 0.0)
                tree[m][per] += o.total_amount

            groups = []
            for m, periods in tree.items():
                rows = [{'period': per, 'amount': amt} for per, amt in periods.items()]
                groups.append({'mode': m, 'rows': rows,
                            'subtotal': sum(r['amount'] for r in rows)})
            return {'mode': 'by_mode', 'granularity': gran,
                    'groups': sorted(groups, key=lambda g: g['mode']),
                    'grand_total': sum(o.total_amount for o in orders)}

        # --- Bankwise ---
        if self.report_type == 'bank':
            groups = {}
            for o in orders:
                groups.setdefault(o.treasury_bank_id, []).append(o)
            data = [{
                'bank': bank.display_name or _('Unspecified'),
                'rows': [row(o) for o in recs],
                'subtotal': sum(o.total_amount for o in recs),
            } for bank, recs in groups.items()]
            return {'mode': 'bank', 'groups': sorted(data, key=lambda g: g['bank']),
                    'grand_total': sum(o.total_amount for o in orders)}

        # --- Treasury -> Bank -> Period (default) ---
        tree = {}
        for o in orders:
            t = t_labels.get(o.treasury_type, o.treasury_type or _('Unspecified'))
            b = o.treasury_bank_id.display_name or _('Unspecified')
            p = o.date.strftime('%b %Y') if o.date else ''
            tree.setdefault(t, {}).setdefault(b, {}).setdefault(p, []).append(o)

        data = []
        for t, banks in tree.items():
            tb = {'treasury': t, 'banks': [], 'subtotal': 0.0}
            for b, periods in banks.items():
                bb = {'bank': b, 'periods': [], 'subtotal': 0.0}
                for p, recs in periods.items():
                    sub = sum(o.total_amount for o in recs)
                    bb['periods'].append({'period': p, 'rows': [row(o) for o in recs],
                                        'subtotal': sub})
                    bb['subtotal'] += sub
                tb['banks'].append(bb)
                tb['subtotal'] += bb['subtotal']
            data.append(tb)
        return {'mode': 'treasury_bank_period', 'groups': data,
                'grand_total': sum(o.total_amount for o in orders)}

    def action_generate(self):
        self.ensure_one()
        pdf, _ct = self.env['ir.actions.report']._render_qweb_pdf(
            'tbip_payment_processing.action_report_payment_release', res_ids=self.ids)
        self.write({'report_file': base64.b64encode(pdf),
                    'report_filename': 'Payment_Release_Report.pdf'})
        return {'type': 'ir.actions.act_window', 'res_model': self._name,
                'res_id': self.id, 'view_mode': 'form', 'target': 'new'}