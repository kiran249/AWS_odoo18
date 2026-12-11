from odoo import models,fields, api, _
from odoo.tools import float_is_zero


class AccountMove(models.Model):
    _inherit = 'account.move'


    def _update_encumbrance_to_commitment(self):
        Analytic = self.env['account.analytic.line']

        for move in self:
            if not move.is_purchase_document():
                continue
            for invoice_line in move.invoice_line_ids:

                # Skip section/note lines
                if invoice_line.display_type:
                    continue

                purchase_lines = invoice_line.purchase_line_ids
                if not purchase_lines:
                    continue

                billed_amount = abs(invoice_line.price_subtotal)

                for po_line in purchase_lines:

                    encumbrance = Analytic.search([
                        ('purchase_line_id', '=', po_line.id),
                        ('is_encumbrance', '=', True),
                    ], limit=1)

                    if not encumbrance:
                        continue

                    remaining = abs(encumbrance.amount) - billed_amount

                    if remaining <= 0:
                        encumbrance.amount = 0
                    else:
                        encumbrance.amount = -remaining

                    commitment = Analytic.search([
                        ('move_line_id', '=', invoice_line.id),
                        ('is_commitment', '=', True),
                    ], limit=1)

                    if commitment:
                        commitment.amount = -billed_amount
    
    def write(self, vals):
        result = super().write(vals)
        if vals.get('state') == 'approved':
            self._update_encumbrance_to_commitment()
        return result
