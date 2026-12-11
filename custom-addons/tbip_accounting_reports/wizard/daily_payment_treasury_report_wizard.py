from odoo import fields, models, _, api
from odoo.exceptions import UserError, ValidationError
from lxml import etree


class DailyPaymentTreasuryReportWizard(models.TransientModel):
    _name = 'daily.payment.treasury.report.wizard'
    _description = 'Daily Report on Payments by Treasury'

    date_from = fields.Date(
        string='Date From',
        required=True,
    )

    date_to = fields.Date(
        string='Date To',
        required=True,
    )

    bill_type = fields.Selection(
        selection='_get_bill_type_selection',
        string='Bill Type',
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organization',
    )

    amount_operator = fields.Selection(
        [
            ('=', '='),
            ('>', '>'),
            ('<', '<'),
            ('>=', '>='),
            ('<=', '<='),
            ('!=', '!='),
        ],
        string='Amount Operator',
    )

    amount = fields.Float(
        string='Amount',
    )

    treasury_type = fields.Selection(
        selection='_get_treasury_type_selection',
        string='Treasury Type',
        required=True,
    )

    treasury_bank_id = fields.Many2one(
        'account.journal',
        string='Treasury Bank',
        domain="[('type', 'in', ('bank', 'cash'))]",
    )

    payment_mode = fields.Many2one(
        'account.payment.mode',
        string='Payment Mode',
    )

    payment_status = fields.Selection(
        selection='_get_payment_status_selection',
        string='Payment Status',
    )

    state = fields.Selection(
        [
            ('filters', 'Filters'),
            ('preview', 'Preview'),
        ],
        string='Wizard State',
        default='filters',
        required=True,
    )

    payment_order_line_ids = fields.Many2many(
        'payment.order.line',
        string='Payment Order Lines',
    )

    preview_html = fields.Html(
        string='Report Preview',
        sanitize=False,
    )

    payment_order_status = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Payment Order Status',
    )

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        user = self.env.user
        AnalyticPlan = self.env['account.analytic.plan']
        AnalyticAccount = self.env['account.analytic.account']

        plan = AnalyticPlan.search(
            [('segments', '=', 'segment1')],
            limit=1,
        )

        if not plan:
            return res

        view_meta = res['views'].get('form')

        if not view_meta:
            return res

        arch_str = view_meta.get('arch')

        if not arch_str:
            return res

        try:
            arch = etree.fromstring(
                arch_str if isinstance(arch_str, bytes)
                else arch_str.encode('utf-8')
            )
        except Exception:
            return res

        allowed_values = getattr(
            user,
            'allowed_segment1_ids',
            AnalyticAccount,
        )

        allowed_ids = allowed_values.ids

        if allowed_ids:
            domain = (
                "[('id','child_of',%s),"
                "('block_entries','=',False)]"
                % allowed_ids
            )
        else:
            domain = (
                "[('plan_id','=',%s),"
                "('block_entries','=',False)]"
                % plan.id
            )

        label = plan.name or 'Segment 1'

        for node in arch.xpath("//field[@name='segment1']"):
            node.set('string', label)
            node.set('domain', domain)

        view_meta['arch'] = etree.tostring(
            arch,
            encoding='unicode',
        )

        return res

    def _get_selection_from(self, model_name, field_name):
        field = self.env[model_name].sudo()._fields.get(field_name)

        if not field or field.type != 'selection':
            return []

        return [
            (key, label)
            for key, label in field._description_selection(self.env)
            if key
        ]

    def _get_common_value(self, payment_lines, field_path):
        if not payment_lines:
            return False

        records = payment_lines.mapped(field_path)

        if len(records) != 1:
            return False

        if any(not line.mapped(field_path) for line in payment_lines):
            return False

        return records

    def _get_bill_type_selection(self):
        bill_field = self.env['payment.order.line']._fields.get('bill_id')

        if not bill_field or bill_field.type != 'many2one':
            return []

        bill_model = self.env[bill_field.comodel_name]
        bill_type_field = bill_model._fields.get('bill_type_id')

        if not bill_type_field or bill_type_field.type != 'many2one':
            return []

        return self._get_selection_from(
            bill_type_field.comodel_name,
            'bill_type',
        )

    def _get_treasury_type_selection(self):
        return self._get_selection_from(
            'payment.order', 'treasury_type'
        )

    def _get_payment_status_selection(self):
        return self._get_selection_from(
            'payment.order.line', 'payment_state'
        )

    def _check_filters(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValidationError(
                _('Date From cannot be later than Date To.')
            )

        if self.amount_operator and self.amount is None:
            raise ValidationError(
                _('Please enter an Amount.')
            )

    def _get_payment_orders(self):
        self.ensure_one()
        self._check_filters()

        domain = [
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('treasury_type', '=', self.treasury_type),
        ]

        if self.segment1:
            domain.append((
                'segment1', '=', self.segment1.id
            ))

        if self.treasury_bank_id:
            domain.append((
                'treasury_bank_id', '=', self.treasury_bank_id.id
            ))

        if self.payment_mode:
            domain.append((
                'payment_mode', '=', self.payment_mode.id
            ))

        if self.payment_order_status:
            domain.append(('state', '=', self.payment_order_status))

        return self.env['payment.order'].search(
            domain,
            order='date asc, id asc',
        )

    def _get_payment_lines(self, payment_orders=None):
        self.ensure_one()

        if payment_orders is None:
            payment_orders = self._get_payment_orders()

        if not payment_orders:
            return self.env['payment.order.line']

        domain = [
            ('payment_order_id', 'in', payment_orders.ids),
        ]

        if self.bill_type:
            domain.append((
                'bill_id.bill_type_id.bill_type',
                '=',
                self.bill_type,
            ))

        if self.payment_status:
            domain.append((
                'payment_state', '=', self.payment_status
            ))

        if self.amount_operator:
            domain.append((
                'amount',
                self.amount_operator,
                self.amount,
            ))

        lines = self.env['payment.order.line'].search(
            domain,
            order='payment_order_id asc, id asc',
        )

        return lines.sorted(
            key=lambda line: (
                line.payment_order_id.date or fields.Date.today(),
                line.payment_order_id.id,
                line.id,
            )
        )

    def _get_currency_totals(self, payment_lines):
        totals = {}

        for line in payment_lines:
            currency = (
                line.currency_id
                or line.payment_order_id.company_id.currency_id
            )

            if not currency:
                continue

            if currency.id not in totals:
                totals[currency.id] = {
                    'currency': currency,
                    'amount': 0.0,
                }

            totals[currency.id]['amount'] += line.amount

        return list(totals.values())

    def _get_report_values(self):
        self.ensure_one()

        payment_orders = self._get_payment_orders()
        payment_lines = self._get_payment_lines(payment_orders)

        filtered_orders = payment_lines.mapped('payment_order_id')

        bill_type_label = False
        treasury_bank_label = False
        payment_mode_label = False
        vendor_label = False

        hide_bill_type = False
        hide_treasury_bank = False
        hide_payment_mode = False
        hide_vendor = False

        if self.bill_type:
            bill_type_label = dict(
                self._fields['bill_type']._description_selection(self.env)
            ).get(self.bill_type, '')
            hide_bill_type = True
        else:
            bill_types = self._get_common_value(
                payment_lines,
                'bill_id.bill_type_id',
            )

            if bill_types:
                bill_type_label = dict(
                    bill_types[0]._fields['bill_type']._description_selection(self.env)
                ).get(bill_types[0].bill_type, '')
                hide_bill_type = bool(bill_type_label)

        if self.treasury_bank_id:
            treasury_bank_label = self.treasury_bank_id.display_name
            hide_treasury_bank = True
        else:
            banks = self._get_common_value(
                payment_lines,
                'payment_order_id.treasury_bank_id',
            )

            if banks:
                treasury_bank_label = banks.display_name
                hide_treasury_bank = True

        if self.payment_mode:
            payment_mode_label = self.payment_mode.display_name
            hide_payment_mode = True
        else:
            modes = self._get_common_value(
                payment_lines,
                'payment_order_id.payment_mode',
            )

            if modes:
                payment_mode_label = modes.display_name
                hide_payment_mode = True

        vendors = self._get_common_value(
            payment_lines,
            'partner_id',
        )

        if vendors:
            vendor_label = vendors.display_name
            hide_vendor = True

        return {
            'wizard': self,
            'payment_orders': filtered_orders,
            'payment_lines': payment_lines,
            'total_orders': len(filtered_orders),
            'total_lines': len(payment_lines),
            'currency_totals': self._get_currency_totals(payment_lines),
            'report_date': fields.Date.context_today(self),
            'date_from': self.date_from,
            'date_to': self.date_to,

            'bill_type_label': bill_type_label,
            'treasury_bank_label': treasury_bank_label,
            'payment_mode_label': payment_mode_label,
            'vendor_label': vendor_label,

            'hide_bill_type': hide_bill_type,
            'hide_treasury_bank': hide_treasury_bank,
            'hide_payment_mode': hide_payment_mode,
            'hide_vendor': hide_vendor,
        }

    def _reopen_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Daily Report on Payments by Treasury'),
            'res_model': 'daily.payment.treasury.report.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    def action_preview(self):
        self.ensure_one()

        values = self._get_report_values()

        self.payment_order_line_ids = [
            (6, 0, values['payment_lines'].ids)
        ]

        self.preview_html = self.env['ir.qweb']._render(
            'tbip_accounting_reports.daily_payment_treasury_report_preview',
            values,
        )

        self.state = 'preview'

        return self._reopen_action()

    def action_back(self):
        self.ensure_one()
        self.state = 'filters'
        return self._reopen_action()

    def action_print_pdf(self):
        self.ensure_one()

        payment_lines = self._get_payment_lines()

        if not payment_lines:
            raise UserError(
                _('No payment order lines found for the selected filters.')
            )

        self.payment_order_line_ids = [
            (6, 0, payment_lines.ids)
        ]

        return self.env.ref(
            'tbip_accounting_reports.action_daily_payment_treasury_report_pdf'
        ).report_action(
            self,
            data={'wizard_id': self.id},
        )