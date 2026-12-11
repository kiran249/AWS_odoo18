from odoo import _, api, models


class ApprovalHistoryReportWizard(models.TransientModel):
    _inherit = 'tier.approval.history.wizard'

    @api.model
    def _get_known_history_document_fields(self):
        return super()._get_known_history_document_fields() + [
            ('payment_order_id', 'payment.order'),
        ]

    @api.model
    def _get_document_type_selection(self):
        selection = super()._get_document_type_selection()
        if 'payment_order' in dict(selection):
            return selection
        return selection + [('payment_order', _('Payment Order'))]

    @api.model
    def _get_model_document_types(self):
        res = super()._get_model_document_types()
        res['payment.order'] = 'payment_order'
        return res

    @api.model
    def _get_reference_labels(self):
        res = super()._get_reference_labels()
        res.setdefault('payment_order', (10, _('Payment Order Ref.')))
        res.setdefault('vendor_bill', (30, _('Vendor Bill Ref.')))
        return res

    def _get_related_references(self, documents_by_model):
        refs = super()._get_related_references(documents_by_model)

        if 'payment.order.line' not in self.env:
            return refs

        Line = self.env['payment.order.line'].sudo()
        moves = documents_by_model.get('account.move')
        orders = documents_by_model.get('payment.order')

        if moves:
            for line in Line.search([('bill_id', 'in', moves.ids)]):
                if line.payment_order_id:
                    refs[('account.move', line.bill_id.id)][
                        'payment_order'
                    ].add(self._doc_name(line.payment_order_id))

        if orders:
            for line in Line.search([
                ('payment_order_id', 'in', orders.ids),
                ('bill_id', '!=', False),
            ]):
                refs[('payment.order', line.payment_order_id.id)][
                    'vendor_bill'
                ].add(self._doc_name(line.bill_id))

        return refs

    def _get_document_specific_values(self, record, info):
        if record._name == 'payment.order':
            info.update({
                'document_date': record.date,
                'journal': record.treasury_bank_id.display_name or '',
                'amount': record.total_amount,
            })
            return

        super()._get_document_specific_values(record, info)

        # Debit notes raised by a payment reversal refer to their order.
        if (
            record._name == 'account.move'
            and record.move_type == 'in_refund'
            and 'reversal_order_id' in record._fields
        ):
            self._add_reference(info, 'payment_order', record.reversal_order_id)
