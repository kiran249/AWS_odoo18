from odoo import api, fields, models
from odoo.exceptions import UserError


class ChequeManagement(models.Model):
    _name = 'cheque.management'
    _description = 'Cheque Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # FIN.P06.8: allowed status changes. A used (cleared) cheque is final;
    # a cancelled cheque only goes back to draft through Reset to Draft
    # (manager only, see action_draft).
    _ALLOWED_TRANSITIONS = {
        'draft': ('issued', 'cancelled'),
        'issued': ('cleared', 'bounced', 'cancelled'),
        'bounced': ('cancelled',),
        'cleared': (),
        'cancelled': ('draft',),
    }

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    cheque_number = fields.Char(string='Cheque Number')
    serial_number = fields.Char(string='Serial Number')
    cheque_book_id = fields.Many2one(
        comodel_name='cheque.book',
        string='Chequebook',
        required=True,
    )
    cheque_leaf_id = fields.Many2one(
        comodel_name='cheque.leaf',
        string='Cheque Leaf',
    )
    payment_id = fields.Many2one(
        comodel_name='account.payment',
        string='Payment Reference',
    )
    bank_account_id = fields.Many2one(
        comodel_name='res.partner.bank',
        string='Bank Account',
        related='cheque_book_id.bank_account_id',
        store=True,
    )
    memo = fields.Char(string='Memo')
    notes = fields.Text(string='Notes')
    party_id = fields.Many2one(
        comodel_name='res.partner',
        string='Issued To / Party',
    )
    cheque_amount = fields.Monetary(
        string='Cheque Amount',
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    issue_date = fields.Date(
        string='Issue Date',
        default=fields.Date.context_today,
    )
    cleared_date = fields.Date(string="Cleared On", readonly=True, copy=False, tracking=True)
    bounced_date = fields.Date(string="Bounced On", readonly=True, copy=False, tracking=True)
    cancelled_date = fields.Date(string="Cancelled On", readonly=True, copy=False, tracking=True)
    location_id = fields.Many2one(
        "stock.location", string="Treasury Location", readonly=True, copy=False, index=True,
        help="Location of the cheque book when the cheque was issued.",
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('issued', 'Issued'),
            ('cleared', 'Cleared'),
            ('bounced', 'Bounced'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        tracking=True,
    )
    cancellation_reason = fields.Text(string="Cancellation Reason",
        copy=False
    )

    reissue_of_id = fields.Many2one("cheque.management", string="Reissue Of", copy=False)
    reissued_payment_count = fields.Integer(compute="_compute_reissued_payment_count")

    def _compute_reissued_payment_count(self):
        Payment = self.env["account.payment"]
        for record in self:
            record.reissued_payment_count = Payment.search_count([
                ("cheque_reissue_of_id", "=", record.id)
            ])

    def action_view_reissued_payments(self):
        self.ensure_one()
        payments = self.env["account.payment"].search([
            ("cheque_reissue_of_id", "=", self.id)
        ])
        return {
            "type": "ir.actions.act_window",
            "name": "Reissued Payments",
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("id", "in", payments.ids)],
        }

    def action_reissue(self):
        self.ensure_one()
        if self.state != "cancelled":
            raise UserError("Only a Cancelled cheque can be reissued.")
        original = self.payment_id
        if not original:
            raise UserError("No original payment found to copy details from.")

        context = {
            "default_cheque_reissue_of_id": self.id,
            "default_payment_type": original.payment_type,
            "default_partner_type": original.partner_type,
            "default_partner_id": original.partner_id.id,
            "default_amount": self.cheque_amount,
            "default_memo": self.memo or "",
            "default_journal_id": original.journal_id.id,
            "default_payment_method_line_id": original.payment_method_line_id.id,
            "default_location_id": original.location_id.id,
            'default_is_payment_request': True,
            "default_treasury_type": original.treasury_type,
        }
        for i in range(1, 11):
            field_name = "segment%d" % i
            if field_name in original._fields:
                value = getattr(original, field_name)
                if value:
                    context["default_%s" % field_name] = value.id

        return {
            "type": "ir.actions.act_window",
            "name": "Reissue Cheque",
            "res_model": "account.payment",
            "view_mode": "form",
            "context": context,
        }

    def action_cancel(self):
        for rec in self:
            if not rec.cancellation_reason:
                raise UserError(
                    "A cancellation reason is required before cancelling %s."
                    % rec.name
                )
        self.write({'state': 'cancelled'})

    def _check_state_transition(self, new_state):
        for rec in self:
            if rec.state == new_state:
                continue
            if new_state not in self._ALLOWED_TRANSITIONS.get(rec.state, ()):
                labels = dict(self._fields['state'].selection)
                raise UserError(
                    "Cheque %s cannot change from %s to %s."
                    % (rec.name, labels.get(rec.state), labels.get(new_state))
                )

    _STATE_DATE_FIELDS = {
        'cleared': 'cleared_date',
        'bounced': 'bounced_date',
        'cancelled': 'cancelled_date',
    }

    def write(self, vals):
        if 'state' in vals:
            self._check_state_transition(vals['state'])
            date_field = self._STATE_DATE_FIELDS.get(vals['state'])
            if date_field and date_field not in vals:
                vals = dict(vals, **{date_field: fields.Date.context_today(self)})
            if vals['state'] == 'draft':
                vals = dict(vals, cancelled_date=False)
        res = super().write(vals)
        if 'state' in vals:
            for record in self:
                if record.cheque_leaf_id:
                    record.cheque_leaf_id.state = record.state
        return res
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('cheque_book_id') and not vals.get('location_id'):
                vals['location_id'] = self.env['cheque.book'].browse(
                    vals['cheque_book_id']).location_id.id
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('cheque.management') or 'New'
        records = super().create(vals_list)
        for record in records:
            if record.cheque_leaf_id:
                record.cheque_leaf_id.state = record.state
        return records

    def action_issue(self):
        self.write({'state': 'issued'})

    def action_clear_cheque(self):
        self.write({'state': 'cleared'})

    def action_bounce_cheque(self):
        self.write({'state': 'bounced'})

    def action_draft(self):
        """Reset a cancelled cheque (e.g. cancelled by mistake) so its leaf
        can be used again. Accounting managers only; never for a cheque that
        was already reissued."""
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError("Only accounting managers can reset a cheque to draft.")
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(
                    "Only a cancelled cheque can be reset to draft (%s)." % rec.name)
            if rec.reissued_payment_count:
                raise UserError(
                    "Cheque %s was already reissued and cannot be reset." % rec.name)
        self.write({'state': 'draft'})