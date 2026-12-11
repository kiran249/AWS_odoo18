# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
from markupsafe import Markup


class AccountPayment(models.Model):
    _inherit = "account.payment"

    location_id = fields.Many2one(
        "stock.location",
        string="Treasury Location",
        domain="[('segment1', '=', segment1), ('treasury_type', '=', treasury_type)]",
    )
    cheque_book_id = fields.Many2one(
        "cheque.book",
        string="Chequebook",
        domain="[('location_id', '=', location_id), ('state', '=', 'approved')]",
    )
    cheque_leaf_id = fields.Many2one(
        "cheque.leaf",
        string="Cheque Leaf Number",
        domain="[('cheque_book_id', '=', cheque_book_id), ('state', '=', 'draft')]",
    )
    cheque_management_id = fields.Many2one(
        "cheque.management",
        string="Cheque Management",
        copy=False,
    )
    cheque_management_count = fields.Integer(compute="_compute_cheque_management_count")
    low_cheque_stock_warning = fields.Boolean(compute="_compute_low_cheque_stock_warning")
    cheque_reissue_of_id = fields.Many2one("cheque.management", string="Reissue Of Cheque")
    cheque_cancel_reason = fields.Text(string="Cheque Cancellation Reason")
    low_cheque_stock_notified = fields.Boolean(default=False, copy=False)


    @api.onchange('payment_mode')
    def _onchange_payment_mode(self):
        """Toggle and clear cheque fields based on the selected payment mode."""
        is_cheque = bool(self.payment_mode) and self.payment_mode.payment_category == 'cheque'
        self.show_cheque_fields = is_cheque
        if not is_cheque:
            # wipe any cheque data entered under a previous cheque selection
            self.location_id = False
            self.cheque_book_id = False
            self.cheque_leaf_id = False
            self.cheque_no = False


    @api.onchange('location_id', 'cheque_book_id')
    def _onchange_cheque_book_id(self):
        """Auto-pick the next unused cheque leaf when a book is chosen."""
        if not self.location_id:
            self.cheque_book_id = False
        if not self.cheque_book_id:
            self.cheque_leaf_id = False
            return

        used_leaf_ids = self.env['account.payment'].search([
            ('cheque_leaf_id', '!=', False),
            ('id', '!=', self._origin.id),
        ]).mapped('cheque_leaf_id').ids

        next_leaf = self.env['cheque.leaf'].search([
            ('cheque_book_id', '=', self.cheque_book_id.id),
            ('state', '=', 'draft'),
            ('id', 'not in', used_leaf_ids),
        ], order='cheque_number_int asc', limit=1)
        self.cheque_leaf_id = next_leaf

        return {'domain': {'cheque_leaf_id': [
            ('cheque_book_id', '=', self.cheque_book_id.id),
            ('state', '=', 'draft'),
            ('id', 'not in', used_leaf_ids),
        ]}}


    @api.onchange('cheque_leaf_id')
    def _onchange_cheque_leaf_id(self):
        """Fill cheque_no from whichever leaf is set — auto-picked OR manually chosen."""
        self.cheque_no = self.cheque_leaf_id.cheque_number if self.cheque_leaf_id else False


    @api.depends("cheque_book_id", "location_id")
    def _compute_low_cheque_stock_warning(self):
        """FIN.P06.9: unused leaves of all approved books at the location for
        the same cheque product and bank account, below the limit."""
        Book = self.env["cheque.book"]
        for payment in self:
            book = payment.cheque_book_id
            payment.low_cheque_stock_warning = bool(book) and Book._is_low_cheque_stock(
                payment.location_id or book.location_id,
                book.product_id, book.bank_account_id,
            )

    def action_notify_low_cheque_stock(self):
        self.ensure_one()
        location = self.location_id
        if not location or not location.responsible_user_id:
            raise UserError(
                "No Responsible User is set for %s - cannot send "
                "notification." % (location.display_name if location else "the selected treasury")
            )
        user = location.responsible_user_id
        if not user.email:
            raise UserError(
                "%s has no email address set - cannot send notification."
                % user.name
            )
        template = self.env.ref(
            "tbip_cheque_management.mail_template_low_cheque_stock",
            raise_if_not_found=False,
        )
        if template:
            template.send_mail(self.cheque_book_id.id, force_send=True)
        else:
            self.env["mail.mail"].create({
                "subject": "Low cheque stock: %s at %s" % (
                    self.cheque_book_id.display_name, location.display_name
                ),
                "email_to": user.email,
                "body_html": (
                    "<p>Unused leaves remaining for <b>%s</b> at <b>%s</b> "
                    "are below the warning limit.</p>"
                    "<p>Please arrange a transfer or new acquisition.</p>"
                ) % (self.cheque_book_id.product_id.display_name, location.display_name),
            }).send()

        self.message_post(
            body="Low cheque stock notification sent to %s (%s) for %s."
            % (user.name, user.email, self.cheque_book_id.display_name)
        )

        picking = self._create_replenishment_transfer()
        self.low_cheque_stock_notified = True

        return {
            "type": "ir.actions.act_window",
            "name": "Replenishment Transfer",
            "res_model": "stock.picking",
            "view_mode": "form",
            "res_id": picking.id,
        }

    def _create_replenishment_transfer(self):
        self.ensure_one()
        book = self.cheque_book_id
        source_location = book.source_location_id
        if not source_location:
            raise UserError(
                "%s has no Source Location set - cannot create a "
                "replenishment transfer automatically." % book.name
            )
        picking_type = self.env["stock.picking.type"].search([
            ("code", "=", "internal"),
            ("warehouse_id.company_id", "=", book.company_id.id),
        ], limit=1)
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": source_location.id,
            "location_dest_id": self.location_id.id,
            "origin": "Low stock replenishment - %s" % book.name,
        })
        self.env["stock.move"].create({
            "name": book.product_id.display_name,
            "picking_id": picking.id,
            "product_id": book.product_id.id,
            "product_uom_qty": 1,
            "product_uom": book.product_id.uom_id.id,
            "location_id": source_location.id,
            "location_dest_id": self.location_id.id,
        })
        return picking

    def _compute_cheque_management_count(self):
        for payment in self:
            payment.cheque_management_count = 1 if payment.cheque_management_id else 0

    def action_view_cheque_management(self):
        self.ensure_one()
        if not self.cheque_management_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": "Cheque Management",
            "res_model": "cheque.management",
            "view_mode": "form",
            "res_id": self.cheque_management_id.id,
        }

    @api.onchange("cheque_no")
    def _onchange_cheque_no_set_leaf_serial(self):
        """cheque_no comes from the payment-processing module - the real
        bank-printed cheque serial. Capture it onto the selected leaf's
        serial_number the moment it's typed."""
        if self.cheque_leaf_id and self.cheque_no:
            self.cheque_leaf_id.serial_number = self.cheque_no

    def _prepare_cheque_management_vals(self):
        self.ensure_one()
        return {
            "cheque_number": self.cheque_leaf_id.cheque_number,
            "serial_number": self.cheque_no or self.cheque_leaf_id.serial_number,
            "cheque_book_id": self.cheque_book_id.id,
            "cheque_leaf_id": self.cheque_leaf_id.id,
            "payment_id": self.id,
            "memo": self.memo,
            "party_id": self.partner_id.id,
            "cheque_amount": self.amount,
            "currency_id": self.currency_id.id,
            "issue_date": self.date,
            "reissue_of_id": self.cheque_reissue_of_id.id if self.cheque_reissue_of_id else False,
            "state": "issued",
        }

    # def action_post(self):
    #     res = super().action_post()
    #     for payment in self:
    #         if not payment.cheque_leaf_id or payment.cheque_management_id:
    #             continue
    #         if payment.cheque_leaf_id.state == "issued":
    #             raise ValidationError(
    #                 "Cheque leaf %s is already issued." % payment.cheque_leaf_id.display_name
    #             )
    #         if payment.cheque_no:
    #             payment.cheque_leaf_id.serial_number = payment.cheque_no
    #         cheque = self.env["cheque.management"].create(
    #             payment._prepare_cheque_management_vals()
    #         )
    #         payment.cheque_management_id = cheque.id
    #         payment.cheque_leaf_id.write({
    #             "cheque_management_id": cheque.id,
    #             "state": "issued",
    #         })
    #         payment.cheque_book_id._check_completion()
    #     return res

    # def write(self, vals):
    #     res = super().write(vals)
    #     if vals.get("state") == "paid":
    #         cheques = self.mapped("cheque_management_id").filtered(lambda c: c.state == "issued")
    #         cheques.action_clear_cheque()
    #     return res
    
    def _is_cheque_payment(self):
        self.ensure_one()
        mode = self.payment_mode if "payment_mode" in self._fields else False
        return bool(mode) and mode.payment_category == "cheque"

    def write(self, vals):
        # A cheque payment can only get a bank result once its cheque exists
        if vals.get("payment_state") in ("paid", "rejected"):
            missing = self.filtered(
                lambda p: p._is_cheque_payment() and not p.cheque_management_id
            )
            if missing:
                raise UserError(_(
                    "Issue the cheque (Update Cheque Details) before marking "
                    "payment %s as paid or rejected.",
                    ", ".join(missing.mapped("name")),
                ))
        cheques = self.mapped("cheque_management_id").filtered(lambda c: c.state == "issued")
        res = super().write(vals)
        if vals.get('payment_state') == 'paid':
            cheques.action_clear_cheque()
        elif vals.get('payment_state') == 'rejected':
            cheques.action_bounce_cheque()
            for payment in self:
                payment.action_notify()
        return res


    # def action_cancel(self):
    #     res = super().action_cancel()
    #     for payment in self.filtered("cheque_management_id"):
    #         cheque = payment.cheque_management_id
    #         if cheque.state != "cancelled":
    #             cheque.write({"cancellation_reason": payment.cheque_cancel_reason or "Payment cancelled."})
    #             cheque.action_cancel()
    #     return res
    
    def _cheque_cancel_text(self, default_text):
        """Real reason typed on the payment (the payment cancel wizard
        stores it in cancellation_reason), else the default text."""
        self.ensure_one()
        return (
            (self.cancellation_reason if "cancellation_reason" in self._fields else False)
            or self.cheque_cancel_reason or default_text
        )

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('skip_cheque_cancel'):
            for payment in self.filtered("cheque_management_id"):
                cheque = payment.cheque_management_id
                if cheque.state not in ("cancelled", "cleared"):
                    cheque.write({"cancellation_reason":
                                  payment._cheque_cancel_text("Payment cancelled.")})
                    cheque.action_cancel()
        return res

    def action_draft(self):
        res = super().action_draft()
        for payment in self.filtered("cheque_management_id"):
            cheque = payment.cheque_management_id
            if cheque.state not in ("cancelled", "cleared"):
                cheque.write({"cancellation_reason":
                              payment._cheque_cancel_text("Payment reset to draft.")})
                cheque.action_cancel()
        return res
    
    # ---------------------cheque procesing methods-------------------------------------------------------------

    def cheque_issue(self):
        for payment in self:
            if payment.cheque_management_id:
                continue
            if not (payment.cheque_book_id and payment.cheque_leaf_id and payment.cheque_no):
                raise ValidationError(_(
                    "Select the Chequebook and Cheque Leaf Number before "
                    "issuing the cheque."
                ))
            book = payment.cheque_book_id
            leaf = payment.cheque_leaf_id
            if leaf.cheque_book_id != book:
                raise ValidationError(_(
                    "Cheque leaf %(leaf)s does not belong to chequebook %(book)s.",
                    leaf=leaf.display_name, book=book.display_name,
                ))
            if leaf.state != "draft":
                raise ValidationError(_(
                    "Cheque leaf %(leaf)s cannot be used (status: %(state)s).",
                    leaf=leaf.display_name, state=leaf.state,
                ))
            if book.state != "approved":
                raise ValidationError(_(
                    "Chequebook %s is not approved.", book.display_name))
            journal_bank = payment.journal_id.bank_account_id
            if journal_bank and book.bank_account_id != journal_bank:
                raise ValidationError(_(
                    "Chequebook %(book)s belongs to bank account %(book_bank)s, "
                    "but the payment is made from %(pay_bank)s.",
                    book=book.display_name,
                    book_bank=book.bank_account_id.display_name,
                    pay_bank=journal_bank.display_name,
                ))
            leaf.serial_number = payment.cheque_no
            cheque = self.env["cheque.management"].create(
                payment._prepare_cheque_management_vals()
            )
            payment.cheque_management_id = cheque.id
            leaf.write({
                "cheque_management_id": cheque.id,
                "state": "issued",
            })
            book._check_completion()
        return True
    
    def action_notify(self):
        self.ensure_one()
        bill = self.bill_id
        cancellation_reason = "The cheque got bounced."

        self.with_context(skip_cheque_cancel=True).action_cancel()
        # self.payment_state = 'canceled'

        if bill:
            # recipients: bill creator + reviewers (done_by on each reviewer line)
            reviewer_users = bill.review_ids.mapped('done_by')   # users who completed each tier review
            recipient_users = (bill.create_uid | reviewer_users) \
                .filtered(lambda u: u.active and u.partner_id)
            recipient_partners = recipient_users.mapped('partner_id')

            # @mention anchors — makes the users clickable/visible in the chatter body
            mentions = Markup(' ').join(
                Markup('<a href="#" class="o_mail_redirect" data-oe-model="res.partner" '
                       'data-oe-id="%s">@%s</a>') % (p.id, p.name)
                for p in recipient_partners)

            body = Markup("%s<br/>Payment %s was cancelled.<br/>Reason: %s") % (
                mentions, self.name or '', cancellation_reason)

            bill.message_post(
                body=body,
                subject=_("Payment Cancelled"),
                partner_ids=recipient_partners.ids,
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )

            # to-do for the creator (unchanged from before)
            bill.activity_schedule(
                act_type_xmlid='mail.mail_activity_data_todo',
                summary=_("Follow up on cancelled payment"),
                note=cancellation_reason,
                user_id=bill.create_uid.id,
            )

        tag = self.env.ref('tbip_payment_processing.bill_correction_tag_returned',raise_if_not_found=False)
        if tag:
            self.correction_tag_ids = [(4, tag.id)]      # the payment
            if bill:
                bill.correction_tag_ids = [(4, tag.id)]  # the bill

        return True