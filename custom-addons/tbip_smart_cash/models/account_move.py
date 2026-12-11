from odoo import api, fields, models, _, Command
from odoo.exceptions import ValidationError, UserError

SCR_BILL = 'smart_cash_request_bill'
SCR_SETTLEMENT = 'smart_cash_request_settlement_bill'


class AccountMove(models.Model):
    _inherit = "account.move"

    smart_cash_request_id = fields.Many2one(
        'smart.cash.request',
        string='Smart Cash Request',
        compute='_compute_smart_cash_request_id',
        store=True,
    )
    smart_cash_bill_id = fields.Many2one(
        'account.move',
        string='Smart Cash Bill',
        copy=False,
    )
    smart_cash_settlement_id = fields.Many2one(
    'account.move',
    string='Smart Cash Settlement',
    copy=False,
    index=True,
    )
    contract_product_ids = fields.Many2many(
        "product.product",
        compute="_compute_contract_product_ids",
    )

    # settlement bills pointing at this (smart cash) bill
    settlement_move_ids = fields.One2many(
        'account.move', 'smart_cash_bill_id', string='Settlement Bills', copy=False)

    # on the SETTLEMENT bill: sum of the Settlement Amount typed on its lines
    settlement_total = fields.Monetary(
        string='Total Settlement', compute='_compute_settlement_total',
        store=True, currency_field='currency_id')

    # on the SMART CASH bill: how much has been settled / is left
    settled_amount = fields.Monetary(
        string='Settled Amount', compute='_compute_settled_amounts',
        store=True, currency_field='currency_id')
    unsettled_amount = fields.Monetary(
        string='Unsettled Amount', compute='_compute_settled_amounts',
        store=True, currency_field='currency_id')
    smart_cash_payment_ids = fields.One2many("account.payment", "smart_cash_bill_id")
    smart_cash_paid = fields.Boolean(compute="_compute_smart_cash_paid", store=True)
    smart_cash_settlement_approved = fields.Boolean(
    compute="_compute_smart_cash_settlement_approved",
    )

    @api.depends("bill_type_id.bill_type", "state")
    def _compute_smart_cash_settlement_approved(self):
        for move in self:
            move.smart_cash_settlement_approved = (
                move.bill_type_id.bill_type == "smart_cash_request_settlement_bill"
                and move.state == "approved"
            )

    @api.depends("smart_cash_payment_ids.state")
    def _compute_smart_cash_paid(self):
        for rec in self:
            rec.smart_cash_paid = any(
                p.state in ("in_process", "paid") for p in rec.smart_cash_payment_ids)
    
    def write(self, vals):
        res = super().write(vals)
        if vals.get("state") == "approved":
            self.filtered(
                lambda m: m.bill_type_id.bill_type == SCR_SETTLEMENT
            )._smart_cash_release()
        return res


    def _check_budget_for_in_invoice_move(self):
        excluded_moves = self.filtered(
            lambda m: m.bill_type_id
            and m.bill_type_id.bill_type == "smart_cash_request_settlement_bill"
        )

        normal_moves = self - excluded_moves

        if excluded_moves:
            excluded_moves.write({
                "show_confirm_button": True,
                "matched_budget": True,
            })

        if normal_moves:
            return super(AccountMove, normal_moves)._check_budget_for_in_invoice_move() 
    
    # def action_post(self):
    #     if any(m.bill_type_id.bill_type == SCR_SETTLEMENT for m in self):
    #         raise UserError(_("Smart Cash Settlement bills are approved, not posted."))
    #     return super().action_post()
    
    def _smart_cash_release(self):
        """Call when a settlement bill reaches approved."""
        Move = self.env["account.move"]
        for settlement in self:
            request = settlement.smart_cash_bill_id
            company = settlement.company_id
            account = company.smart_cash_receivable_account_id
            if not request or not (company.enable_smart_cash and account):
                continue
            # already released? (check on the clearing entry, not on the bill)
            if Move.search_count([("smart_cash_settlement_id", "=", settlement.id)]):
                continue
            term = request.line_ids.filtered(
                lambda l: l.display_type == "payment_term" and not l.reconciled)
            if not term:
                continue
            amount = min(settlement.settlement_total,
             abs(sum(term.mapped("amount_residual"))))
            if company.currency_id.is_zero(amount):
                continue
            journal = self.env["account.journal"].search(
                [("type", "=", "general"), ("company_id", "=", company.id)], limit=1)
            if not journal:
                raise UserError(_("No miscellaneous journal found."))
            label = _("Smart Cash Settlement %s", settlement.name)
            clearing = Move.create({
                "move_type": "entry",
                "journal_id": journal.id,
                "date": fields.Date.context_today(settlement),
                "ref": label,
                "partner_id": request.partner_id.id,
                "segment1": request.segment1.id,
                "smart_cash_settlement_id": settlement.id,      # link set at creation
                "line_ids": [
                    (0, 0, {"account_id": term[0].account_id.id, "partner_id": request.partner_id.id,
                            "name": label, "debit": amount, "credit": 0.0}),
                    (0, 0, {"account_id": account.id, "partner_id": request.partner_id.id,
                            "name": label, "debit": 0.0, "credit": amount}),
                ],
            })
            clearing.action_post()
            payable_debit = clearing.line_ids.filtered(lambda l: l.account_id == term[0].account_id)
            (term + payable_debit).reconcile() 
    

    # ------------------------------------------------------------------
    # computes
    # ------------------------------------------------------------------
    @api.depends(
        "contract_id",
        "contract_id.order_line",
        "contract_id.order_line.product_id",
    )
    def _compute_contract_product_ids(self):
        for move in self:
            if move.bill_type_id.bill_type == "contract_bill" and move.contract_id:
                move.contract_product_ids = move.contract_id.order_line.filtered(
                    lambda line: line.product_id
                    and line.display_type not in ("line_section", "line_note")
                ).mapped("product_id")
            else:
                move.contract_product_ids = self.env["product.product"]

    @api.depends('bill_type_id', 'bill_type_id.bill_type', 'segment1')
    def _compute_smart_cash_request_id(self):
        SmartCashRequest = self.env['smart.cash.request']
        for rec in self:
            rec.smart_cash_request_id = False
            if rec.segment1 and rec.bill_type_id.bill_type in (SCR_BILL, SCR_SETTLEMENT):
                rec.smart_cash_request_id = SmartCashRequest.search(
                    [('segment1', '=', rec.segment1.id)], limit=1)

    @api.depends('invoice_line_ids.settlement_amount')
    def _compute_settlement_total(self):
        for rec in self:
            rec.settlement_total = sum(rec.invoice_line_ids.mapped('settlement_amount'))

    @api.depends(
        'amount_total',
        'bill_type_id.bill_type',
        'settlement_move_ids.settlement_total',
        'settlement_move_ids.state',
    )
    def _compute_settled_amounts(self):
        for rec in self:
            moves = rec.settlement_move_ids.filtered(lambda m: m.state != 'cancel')
            rec.settled_amount = sum(moves.mapped('settlement_total'))
            rec.unsettled_amount = (
                rec.amount_total - rec.settled_amount
                if rec.bill_type_id.bill_type == SCR_BILL else 0.0)

    # ------------------------------------------------------------------
    # fetched line (same as your original: negative line from the chosen bill)
    # ------------------------------------------------------------------
    def _prepare_settlement_line_vals(self):
        self.ensure_one()
        bill = self.smart_cash_bill_id
        src = bill.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product' and l.product_id
        )[:1]
        if not src:
            return False
        return {
            'display_type': 'product',
            'product_id': src.product_id.id,
            'name': src.name,
            'quantity': 1.0,
            'price_unit': -abs(bill.amount_total),
            'account_id': src.account_id.id,
            'real_account_id': src.real_account_id.id,
            'tax_ids': [Command.set(src.tax_ids.ids)],
        }

    @api.onchange('smart_cash_bill_id')
    def _onchange_smart_cash_bill_id(self):
        for move in self:
            if move.bill_type_id.bill_type != SCR_SETTLEMENT:
                continue
            # drop only the previously fetched (negative) line, keep the lines the user added
            move.invoice_line_ids -= move.invoice_line_ids.filtered(
                lambda l: l.display_type == 'product' and l.price_unit < 0)
            if not move.smart_cash_bill_id:
                continue
            vals = move._prepare_settlement_line_vals()
            if vals:
                move.invoice_line_ids += self.env['account.move.line'].new(vals)

    @api.onchange('invoice_line_ids')
    def _onchange_restore_settlement_line(self):
        """If the user deletes the fetched line, put it straight back."""
        for move in self:
            if (
                move.bill_type_id.bill_type == SCR_SETTLEMENT
                and move.smart_cash_bill_id
                and not move.invoice_line_ids.filtered(
                    lambda l: l.display_type == 'product' and l.price_unit < 0)
            ):
                vals = move._prepare_settlement_line_vals()
                if vals:
                    move.invoice_line_ids += self.env['account.move.line'].new(vals)

    # ------------------------------------------------------------------
    # constraints
    # ------------------------------------------------------------------
    @api.constrains('amount_total', 'smart_cash_request_id', 'state', 'bill_type_id')
    def _check_smart_cash_financial_limit(self):
        for move in self:
            if move.bill_type_id.bill_type != SCR_BILL or move.state == 'cancel':
                continue
            req = move.smart_cash_request_id
            if not req:
                continue

            # serialise concurrent creations against the same request
            self.env.cr.execute(
                "SELECT id FROM %s WHERE id = %%s FOR UPDATE" % req._table, [req.id])

            others = self.search([
                ('smart_cash_request_id', '=', req.id),
                ('id', '!=', move.id),
                ('state', '!=', 'cancel'),
            ])
            bills = others.filtered(lambda m: m.bill_type_id.bill_type == SCR_BILL)
            settlements = others.filtered(
                lambda m: m.bill_type_id.bill_type == SCR_SETTLEMENT and m.state in ('approved', 'posted'))
            # every created (even unpaid) bill is committed; posted settlements give balance back
            available = (
                req.financial_limit
                - sum(bills.mapped('amount_total'))
                + sum(settlements.mapped('settlement_total'))
            )
            if move.amount_total > available:
                raise ValidationError(_(
                    "The bill amount (%(bill_amount)s) exceeds the available balance "
                    "(%(available)s) of Smart Cash Request %(request)s "
                    "(financial limit %(limit)s).",
                    bill_amount=move.amount_total,
                    available=available,
                    request=req.display_name,
                    limit=req.financial_limit,
                ))

    @api.constrains('smart_cash_bill_id', 'invoice_line_ids', 'bill_type_id', 'state')
    def _check_settlement_line(self):
        for move in self.filtered(
            lambda m: m.bill_type_id.bill_type == SCR_SETTLEMENT and m.state != 'cancel'
        ):
            bill = move.smart_cash_bill_id
            if not bill:
                raise ValidationError(_("Select the Smart Cash Bill to settle."))

           

            # 2) settlement amount must be entered before submitting
            if move.state != 'draft' and move.settlement_total <= 0:
                raise ValidationError(_("Enter the Settlement Amount on the bill lines."))

            # 3) cannot settle more than what is still unsettled on the smart cash bill
            others = bill.settlement_move_ids.filtered(
                lambda m: m.id != move.id and m.state != 'cancel')
            unsettled = bill.amount_total - sum(others.mapped('settlement_total'))
            if move.currency_id.compare_amounts(move.settlement_total, unsettled) > 0:
                raise ValidationError(_(
                    "Settlement amount (%(amount)s) exceeds the unsettled amount "
                    "(%(unsettled)s) of %(bill)s.",
                    amount=move.settlement_total, unsettled=unsettled,
                    bill=bill.display_name))


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    settlement_amount = fields.Monetary(
        string='Settlement Amount', copy=False, currency_field='currency_id')

    @api.onchange('settlement_amount')
    def _onchange_settlement_amount(self):
        # the amount the user types becomes the line price, so totals/taxes work as usual
        for line in self:
            if line.settlement_amount:
                line.price_unit = line.settlement_amount