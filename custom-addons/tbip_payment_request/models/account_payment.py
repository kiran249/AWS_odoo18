from odoo import models, fields, api

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    sequence = fields.Integer(default=10)
    
    treasury_type = fields.Selection([
        ('central_treasury', 'State Treasury'),
        ('provincial_treasury', 'Provincial Treasury'),
        ('district_treasury', 'District Treasury'),
        ('self_processing', 'Self Processing')
    ], string='Treasury Type')

    bill_id = fields.Many2one(
    'account.move',
    string='Bill',
    domain="[('treasury_type', '=', treasury_type),"
           " ('move_type', '=', 'in_invoice'),"
           " ('sub_status_id.status_type', '!=', 'blacklisted'),"
           " ('state', '=', 'posted')]",)

    state = fields.Selection(
        selection_add=[
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        ondelete={
            'pending_approval': 'set default',
            'approved': 'set default',
            'rejected': 'set default',
        },
    )

    bill_date = fields.Date(
        related='bill_id.invoice_date',
        string='Bill Date',
        store=True,
    )
    bill_type = fields.Selection(
        related='bill_id.bill_type',
        string='Bill Type',
        store=True,
    )
    priority = fields.Integer(
        related = 'bill_id.bill_type_priority',
        string='Priority',
        store=True,
    )

    @api.onchange('treasury_type')
    def _onchange_treasury_type(self):
        if self.bill_id and self.bill_id.treasury_type != self.treasury_type:
            self.bill_id = False

    @api.onchange('bill_id')
    def _onchange_bill_id(self):
        if self.bill_id:
            bill = self.bill_id
            if bill.partner_id:
                self.partner_id = bill.partner_id
            if bill.partner_bank_id:
                self.partner_bank_id = bill.partner_bank_id
            if bill.segment1:
                self.segment1 = bill.segment1
            if bill.segment3:
                self.segment3 = bill.segment3
            if bill.segment4:
                self.segment4 = bill.segment4
            if bill.segment5:
                self.segment5 = bill.segment5
            if bill.segment6:
                self.segment6 = bill.segment6
        else:
            # bill cleared -> clear the derived fields too
            self.partner_id = False
            self.partner_bank_id = False
            self.segment1 = False
            self.segment3 = False
            self.segment4 = False
            self.segment5 = False
            self.segment6 = False

    @api.onchange('payment_type', 'partner_id', 'destination_account_id', 'bill_id',
                  'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
                  'segment6', 'segment7', 'segment8', 'segment9', 'segment10')
    def onchange_partner_id(self):
        # run the original logic from the other module first
        res = super().onchange_partner_id()

        # now the lines are built — tick full_rec on the one(s) from the selected bill
        if self.bill_id:
            for line in self.due_line_ids:
                if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
                    line.full_rec = True
            for line in self.due_cr_line_ids:
                if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
                    line.full_rec = True

        return res
    
    @api.onchange('payment_type', 'partner_id', 'destination_account_id', 'bill_id', 'amount',
              'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
              'segment6', 'segment7', 'segment8', 'segment9', 'segment10')
    def onchange_partner_id(self):
        res = super().onchange_partner_id()

        if self.bill_id:
            for line in self.due_line_ids:
                if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
                    # tick only when payment amount matches the line's balance
                    line.full_rec = self.currency_id.is_zero(self.amount - line.balance_amount)
                    # push the payment amount into all_amount
                    line.all_amount = self.amount
            for line in self.due_cr_line_ids:
                if line.move_line_id and line.move_line_id.move_id.id == self.bill_id.id:
                    line.full_rec = self.currency_id.is_zero(self.amount - line.balance_amount)
                    line.all_amount = self.amount

        return res