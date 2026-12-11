from odoo import fields, models, api, _
from odoo.exceptions import UserError


class PurchaseOrderCancellationWizard(models.TransientModel):
    _name = "purchase.order.cancellation.wizard"
    _description = "Purchase Order Cancellation / Termination"

    purchase_order_id = fields.Many2one('purchase.order', required=True, ondelete='cascade')
    action_type = fields.Selection(
        [('cancel', 'Cancel'), ('terminate', 'Terminate')], required=True, readonly=True)
    justification = fields.Text(required=True)
    draft_bill_ids = fields.Many2many('account.move', compute='_compute_draft_bills')
    has_draft_bills = fields.Boolean(compute='_compute_draft_bills')

    @api.depends('purchase_order_id', 'action_type')
    def _compute_draft_bills(self):
        for wizard in self:
            if wizard.action_type == 'terminate':
                bills = wizard.purchase_order_id.invoice_ids.filtered(
                    lambda m: m.state not in ('cancel'))
            else:
                bills = self.env['account.move']
            wizard.draft_bill_ids = bills
            wizard.has_draft_bills = bool(bills)

    def action_confirm(self):
        self.ensure_one()
        if self.action_type == 'terminate' and self.has_draft_bills:
            raise UserError(_("This contract has bills. Use 'Cancel Bills and Continue'."))
        return self._finalize()

    def action_cancel_bills_and_continue(self):
        self.ensure_one()
        for bill in self.draft_bill_ids:
            bill.button_cancel()
        return self._finalize()

    def _finalize(self):
        self.ensure_one()
        po = self.purchase_order_id

        final_sub_status = self.env['sub.status'].search([
            ('model_ids.model', '=', 'purchase.order'),
            ('status_type', '=', self.action_type),
        ], limit=1)
        if not final_sub_status:
            raise UserError(
                _("Sub status '%s' is not configured for Purchase Orders.") % self.action_type)

        # record the final approval first, so it cannot overwrite what is set below
        po.with_context(skip_closure_wizard=True).validate_tier()

        vals = {'sub_status_id': final_sub_status.id}
        if self.action_type == 'cancel':
            vals['state'] = 'cancel'
        elif self.action_type == 'terminate':
            vals['state'] = 'terminate'
            po._reverse_encumbrance_from_po()
        po.sudo().write(vals)

        self.env['purchase.order.cancellation'].create({
            'purchase_order_id': po.id,
            'justification': self.justification,
        })
        return {'type': 'ir.actions.act_window_close'}