import base64
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PaymentAgeingReportWizard(models.TransientModel):
    _name = 'payment.ageing.report.wizard'
    _description = 'Pending Payments Ageing Report'

    # unpaid / in-pipeline payment requests
    PENDING_STATES = ('to_be_submitted', 'waiting', 'on_hold', 'issued')

    as_of_date = fields.Date(string="As of", required=True, default=fields.Date.context_today)
    treasury_type = fields.Selection([
        ('central_treasury', 'State Treasury'),
        ('provincial_treasury', 'Provincial Treasury'),
        ('district_treasury', 'District Treasury'),
        ('self_processing', 'Self Processing'),
    ], string="Treasury Type")
    journal_ids = fields.Many2many('account.journal', string="Banks",
                                   domain="[('type', 'in', ('bank', 'cash'))]")
    segment1 = fields.Many2one('account.analytic.account', string="Organization")

    report_file = fields.Binary(string="Report")
    report_filename = fields.Char()

    only_unpaid = fields.Boolean(string="Only Unpaid (Pending)", default=True)

    # def _get_pending_payments(self):
    #     self.ensure_one()
    #     domain = [
    #         ('is_payment_request', '=', True),
    #         ('bill_id', '!=', False),
    #         ('payment_state', 'in', self.PENDING_STATES),   # not paid, still live
    #         ('state', 'not in', ('cancel', 'canceled', 'rejected')),
    #     ]
    #     if self.treasury_type:
    #         domain.append(('treasury_type', '=', self.treasury_type))
    #     if self.journal_ids:
    #         domain.append(('journal_id', 'in', self.journal_ids.ids))
    #     if self.segment1:
    #         domain.append(('segment1', '=', self.segment1.id))
    #     # runs as the current user -> respects their record rights
    #     return self.env['account.payment'].search(domain)
    
    def _get_payments(self):
        self.ensure_one()
        domain = [
            ('is_payment_request', '=', True),
            ('bill_id', '!=', False),
            ('state', 'not in', ('cancel', 'canceled', 'rejected')),
        ]
        if self.only_unpaid:
            domain.append(('payment_state', 'in', self.PENDING_STATES))
        if self.treasury_type:
            domain.append(('treasury_type', '=', self.treasury_type))
        if self.journal_ids:
            domain.append(('journal_id', 'in', self.journal_ids.ids))
        if self.segment1:
            domain.append(('segment1', '=', self.segment1.id))
        return self.env['account.payment'].search(domain)

    @staticmethod
    def _bucket(days):
        if days <= 30:
            return '0-30'
        if days <= 60:
            return '31-60'
        if days <= 90:
            return '61-90'
        return '90+'

    def _get_report_data(self):
        self.ensure_one()
        as_of = self.as_of_date
        buckets = ['0-30', '31-60', '61-90', '90+']
        rows, summary = [], {b: {'count': 0, 'amount': 0.0} for b in buckets}

        state_labels = dict(self.env['account.payment']._fields['payment_state']
                            ._description_selection(self.env))

        for p in self._get_payments():
            bill = p.bill_id
            start = bill.create_date.date() if bill.create_date else (bill.invoice_date or as_of)
            age = max((as_of - start).days, 0)
            b = self._bucket(age)
            rows.append({
                'voucher': p.voucher_number or p.name or '',
                'bill_no': bill.name or '',
                'payee': p.partner_id.display_name or '',
                'bill_date': start,
                'amount': p.amount,
                'age': age,
                'bucket': b,
                'status': state_labels.get(p.payment_state, p.payment_state or ''),
            })
            summary[b]['count'] += 1
            summary[b]['amount'] += p.amount

        rows.sort(key=lambda r: r['age'], reverse=True)   # oldest first
        return {
            'as_of': as_of, 'rows': rows, 'buckets': buckets, 'summary': summary,
            'total_amount': sum(r['amount'] for r in rows), 'total_count': len(rows),
        }

    def action_generate(self):
        self.ensure_one()
        pdf, _ct = self.env['ir.actions.report']._render_qweb_pdf(
            'tbip_payment_processing.action_report_payment_ageing', res_ids=self.ids)
        self.write({'report_file': base64.b64encode(pdf),
                    'report_filename': 'Pending_Payments_Ageing.pdf'})
        return {'type': 'ir.actions.act_window', 'res_model': self._name,
                'res_id': self.id, 'view_mode': 'form', 'target': 'new'}