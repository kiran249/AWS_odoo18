from odoo import _, api, models

MOVE_DOCUMENT_TYPES = [
    ('vendor_bill', 'Vendor Bill'),
    ('debit_note', 'Debit Note'),
    ('vendor_credit_note', 'Vendor Credit Note'),
    ('customer_invoice', 'Customer Invoice'),
    ('credit_note', 'Customer Credit Note'),
    ('receipt', 'Receipt'),
    ('journal_entry', 'Journal Entry'),
]

MOVE_TYPE_DOCUMENT_TYPE = {
    'in_invoice': 'vendor_bill',
    'in_refund': 'debit_note',
    'out_invoice': 'customer_invoice',
    'out_refund': 'credit_note',
    'in_receipt': 'receipt',
    'out_receipt': 'receipt',
    'entry': 'journal_entry',
}

# Vendor refunds raised as a payment reversal (tbip_payment_processing,
# is_payment_reversal) are Debit Notes; the others are Vendor Credit Notes.
REFUND_DOCUMENT_TYPES = ('debit_note', 'vendor_credit_note')


class ApprovalHistoryReportWizard(models.TransientModel):
    _inherit = 'tier.approval.history.wizard'

    @api.model
    def _get_known_history_document_fields(self):
        return super()._get_known_history_document_fields() + [
            ('move_id', 'account.move'),
        ]

    @api.model
    def _get_document_type_selection(self):
        selection = super()._get_document_type_selection()
        keys = {key for key, _label in selection}
        return selection + [
            (key, _(label)) for key, label in MOVE_DOCUMENT_TYPES
            if key not in keys
        ]

    @api.model
    def _get_document_type_models(self, document_type):
        res = super()._get_document_type_models(document_type)

        if document_type in dict(MOVE_DOCUMENT_TYPES):
            res.add('account.move')

        return res

    @api.model
    def _get_reference_labels(self):
        res = super()._get_reference_labels()
        res.setdefault('debit_note', (20, _('Debit Note Ref.')))
        res.setdefault('vendor_bill', (30, _('Vendor Bill Ref.')))
        return res

    def _get_document_domain(self, model_name, Model):
        domain = super()._get_document_domain(model_name, Model)

        if model_name != 'account.move' or not self.document_type:
            return domain

        move_types = [
            move_type for move_type, doc_type
            in MOVE_TYPE_DOCUMENT_TYPE.items()
            if doc_type == self.document_type
            or (
                doc_type == 'debit_note'
                and self.document_type in REFUND_DOCUMENT_TYPES
            )
        ]
        domain.append(('move_type', 'in', move_types))

        if (
            self.document_type in REFUND_DOCUMENT_TYPES
            and 'is_payment_reversal' in Model._fields
        ):
            domain.append((
                'is_payment_reversal',
                '=',
                self.document_type == 'debit_note',
            ))

        return domain

    def _get_related_references(self, documents_by_model):
        refs = super()._get_related_references(documents_by_model)
        moves = documents_by_model.get('account.move')

        if moves and 'reversal_bill_id' in moves._fields:
            reversals = self.env['account.move'].sudo().search([
                ('reversal_bill_id', 'in', moves.ids),
            ])
            for reversal in reversals:
                refs[('account.move', reversal.reversal_bill_id.id)][
                    'debit_note'
                ].add(self._doc_name(reversal))

        return refs

    def _get_document_specific_values(self, record, info):
        if record._name != 'account.move':
            return super()._get_document_specific_values(record, info)

        document_type = MOVE_TYPE_DOCUMENT_TYPE.get(
            record.move_type, 'journal_entry'
        )
        if (
            record.move_type == 'in_refund'
            and 'is_payment_reversal' in record._fields
            and not record.is_payment_reversal
        ):
            document_type = 'vendor_credit_note'

        info.update({
            'name': self._doc_name(record),
            'reference': record.ref or '',
            'document_date': record.invoice_date or record.date,
            'document_type': document_type,
            'journal': record.journal_id.display_name or '',
            'amount': record.amount_total,
            'payment_state': self._selection_label(record, 'payment_state')
            if record.is_invoice(include_receipts=True) else '',
        })
        # Sub Status: Vendor Bills (in_invoice) only.
        if record.move_type != 'in_invoice':
            info['sub_status'] = ''
        # References to the related documents only (the document's own
        # number is already shown as Document Number).
        if (
            record.move_type == 'in_refund'
            and 'reversal_bill_id' in record._fields
        ):
            self._add_reference(info, 'vendor_bill', record.reversal_bill_id)
