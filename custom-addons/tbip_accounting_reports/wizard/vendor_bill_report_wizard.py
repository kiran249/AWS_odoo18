from odoo import fields, models, _, api
from odoo.exceptions import UserError, ValidationError
from lxml import etree

SEGMENT_FIELDS = ['segment%d' % i for i in range(1, 11)]

MOVE_TYPE_SELECTION = [
    ('in_invoice', 'Vendor Bill'),
    ('in_refund', 'Vendor Debit Note'),
    ('out_invoice', 'Customer Invoice'),
    ('out_refund', 'Customer Credit Note'),
]

MOVE_TYPE_LABELS = {
    'in_invoice': {
        'title': 'Vendor Bill Report',
        'number': 'Bill No.',
        'date': 'Bill Date',
        'partner': 'Vendor',
    },
    'in_refund': {
        'title': 'Vendor Debit Note Report',
        'number': 'Debit Note No.',
        'date': 'Debit Note Date',
        'partner': 'Vendor',
    },
    'out_invoice': {
        'title': 'Customer Invoice Report',
        'number': 'Invoice No.',
        'date': 'Invoice Date',
        'partner': 'Customer',
    },
    'out_refund': {
        'title': 'Customer Credit Note Report',
        'number': 'Credit No.',
        'date': 'Credit Date',
        'partner': 'Customer',
    },
}


class VendorBillReportWizard(models.TransientModel):
    _name = 'vendor.bill.report.wizard'
    _description = 'Vendor Bill Report Wizard'

    date_from = fields.Date(
        string='Date From',
        required=True,
    )

    date_to = fields.Date(
        string='Date To',
        required=True,
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Vendor',
    )

    move_type = fields.Selection(
        MOVE_TYPE_SELECTION,
        string='Document Type',
        default='in_invoice',
        required=True,
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organization',
    )

    move_state = fields.Selection(
        selection='_get_move_state_selection',
        string='Status',
    )

    treasury_type = fields.Selection(
        selection='_get_treasury_type_selection',
        string='Treasury Type',
    )

    bill_type_id = fields.Many2one(
        'bill.type',
        string='Bill Type',
    )

    state = fields.Selection(
        [('filters', 'Filters'), ('preview', 'Preview')],
        string='Wizard State',
        default='filters',
        required=True,
    )

    preview_html = fields.Html(
        string='Report Preview',
        sanitize=False,
    )

    validation_status = fields.Selection(
        selection=[
            ('no', 'Without validation'),
            ('waiting', 'Waiting'),
            ('pending', 'Pending'),
            ('rejected', 'Rejected'),
            ('validated', 'Validated'),
            ('hold', 'On Hold'),
        ],
        string='Validation Status',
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

    def _get_move_state_selection(self):
        return self._get_selection_from(
            'account.move',
            'state',
        )

    def _get_treasury_type_selection(self):
        return self._get_selection_from(
            'account.move',
            'treasury_type',
        )

    def _get_bills(self):
        self.ensure_one()

        if self.date_from > self.date_to:
            raise ValidationError(
                _('Date From cannot be later than Date To.')
            )

        domain = [
            ('move_type', '=', self.move_type),
            ('invoice_date', '>=', self.date_from),
            ('invoice_date', '<=', self.date_to),
        ]

        if self.partner_id:
            domain.append(
                ('partner_id', '=', self.partner_id.id)
            )

        if self.segment1:
            domain.append(
                ('segment1', '=', self.segment1.id)
            )

        if self.move_state:
            domain.append(
                ('state', '=', self.move_state)
            )

        if self.treasury_type:
            domain.append(
                ('treasury_type', '=', self.treasury_type)
            )

        if self.bill_type_id:
            domain.append(
                ('bill_type_id', '=', self.bill_type_id.id)
            )

        if self.validation_status:
            domain.append(
                ('validation_status', '=', self.validation_status)
            )

        return self.env['account.move'].search(
            domain,
            order='invoice_date asc, id asc',
        )

    def _get_common_value(self, records, field_path):
        if not records:
            return False

        values = []

        for record in records:
            value = record

            for field_name in field_path.split('.'):
                value = value[field_name] if value else False

            if not value:
                return False

            values.append(value)

        first_value = values[0]

        if any(value != first_value for value in values):
            return False

        return first_value

    def _get_currency_totals(self, bills):
        currency_totals = {}

        for bill in bills:
            currency = bill.currency_id

            if currency.id not in currency_totals:
                currency_totals[currency.id] = {
                    'currency': currency,
                    'untaxed_amount': 0.0,
                    'tax_amount': 0.0,
                    'amount': 0.0,
                }

            currency_totals[currency.id]['untaxed_amount'] += bill.amount_untaxed
            currency_totals[currency.id]['tax_amount'] += bill.amount_tax
            currency_totals[currency.id]['amount'] += bill.amount_total

        return list(currency_totals.values())

    def _get_report_values(self):
        self.ensure_one()

        bills = self._get_bills()

        show_bill_type = self.move_type in (
            'in_invoice',
            'in_refund',
        )

        treasury_label = False
        organization_label = False
        bill_type_label = False

        hide_treasury = False
        hide_organization = False
        hide_bill_type = False

        if self.treasury_type:
            treasury_label = dict(
                self._get_treasury_type_selection()
            ).get(self.treasury_type, '')

            hide_treasury = True

        else:
            treasury_type = self._get_common_value(
                bills,
                'treasury_type',
            )

            if treasury_type:
                treasury_label = dict(
                    self._get_treasury_type_selection()
                ).get(treasury_type, '')

                hide_treasury = bool(treasury_label)

        if self.segment1:
            organization_label = self.segment1.display_name
            hide_organization = True

        else:
            organization = self._get_common_value(
                bills,
                'segment1',
            )

            if organization:
                organization_label = organization.display_name
                hide_organization = True

        if show_bill_type:
            if self.bill_type_id:
                bill_type_label = self.bill_type_id.display_name
                hide_bill_type = True

            else:
                bill_type = self._get_common_value(
                    bills,
                    'bill_type_id',
                )

                if bill_type:
                    bill_type_label = bill_type.display_name
                    hide_bill_type = True

        show_organization_column = not hide_organization
        show_treasury_column = not hide_treasury
        show_bill_type_column = (
            show_bill_type and not hide_bill_type
        )

        total_columns = (
            8
            + int(show_organization_column)
            + int(show_treasury_column)
            + int(show_bill_type_column)
        )

        return {
            'wizard': self,
            'bills': bills,
            'labels': MOVE_TYPE_LABELS[self.move_type],
            'move_type_label': dict(
                MOVE_TYPE_SELECTION
            ).get(self.move_type, ''),
            'segment_fields': SEGMENT_FIELDS,
            'currency_totals': self._get_currency_totals(bills),
            'total_bills': len(bills),
            'report_date': fields.Date.context_today(self),
            'date_from': self.date_from,
            'date_to': self.date_to,

            'state_label': dict(
                self._get_move_state_selection()
            ).get(self.move_state, 'All'),

            'treasury_label': treasury_label,
            'organization_label': organization_label,
            'bill_type_label': bill_type_label,

            'hide_treasury': hide_treasury,
            'hide_organization': hide_organization,
            'hide_bill_type': hide_bill_type,

            'show_organization_column': show_organization_column,
            'show_treasury_column': show_treasury_column,
            'show_bill_type_column': show_bill_type_column,

            'total_columns': total_columns,
            'total_columns_before_amount': total_columns - 3,
        }

    def _reopen_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': dict(MOVE_TYPE_SELECTION).get(self.move_type),
            'res_model': self._name,
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': {
                'dialog_size': 'extra-large',
            },
        }

    def action_preview(self):
        self.ensure_one()

        values = self._get_report_values()

        if not values['bills']:
            raise UserError(
                _('No Bills found for the selected filters.')
            )

        self.preview_html = self.env['ir.qweb']._render(
            'tbip_accounting_reports.vendor_bill_report_preview',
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

        values = self._get_report_values()

        if not values['bills']:
            raise UserError(
                _('No vendor bills found for the selected filters.')
            )

        return self.env.ref(
            'tbip_accounting_reports.action_vendor_bill_report_pdf'
        ).report_action(self)
