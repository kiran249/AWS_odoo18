from odoo import api, fields, models, _
from odoo.exceptions import ValidationError,UserError
from lxml import etree
from odoo.fields import Command
import json
import base64
from io import BytesIO
import qrcode
import xlsxwriter
import logging

_logger = logging.getLogger(__name__)

class RevenueReceipt(models.Model):
    _name = "revenue.receipt"
    _description = "Revenue Receipt"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="Receipt Number",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
    )

    date = fields.Date(
        string="Receipt Date",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )

    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    partner_id = fields.Many2one(
        "res.partner",
        string="Payer",
        required=True,
        tracking=True,
    )

    tin = fields.Char(
        string="TIN",
        tracking=True,
    )

    description = fields.Text(
        string="Receipt Details",translate=True
    )

    #amount = fields.Monetary(string="Amount",tracking=True,)

    amount = fields.Monetary(string="Amount",compute="_compute_amount",store=True,tracking=True,)


    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )

    revenue_account_id = fields.Many2one('account.account',string="Revenue Account")

    payment_mode_id = fields.Many2one(
        "account.payment.mode",
        string="Payment Mode",
    )

    payment_category=fields.Selection(related="payment_mode_id.payment_category")

    cheque_status = fields.Selection(
    [
        ("pending", "Pending"),
        ("deposited_not_cleared", "Deposited Not Cleared"),
        ("deposited_cleared", "Deposited Cleared"),
        ("deposited_bounced", "Deposited Bounced")
    ],
    string="Cheque Status",
    tracking=True,
    )

    attachment_ids = fields.Many2many(
        "ir.attachment",
        "revenue_receipt_attachment_rel",
        "receipt_id",
        "attachment_id",
        string="Supporting Documents",
    )

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval","Pending Approval"),
            ("approved", "Approved"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )

    move_id = fields.Many2one(
        "account.move",
        string="Journal Entry",
        readonly=True,
        copy=False,
    )

    amount_in_words = fields.Char(
        string="Amount in Words",
        compute="_compute_amount_in_words",
        store=True,translate=True
    )

    qr_code = fields.Binary(
        string="QR Code",
        attachment=True,
        readonly=True,
    )

    source_type = fields.Selection(
    [
        ("treasury", "Treasury"),
        ("tax_system", "TaxRIS / ASYCUDA"),
        ("bank", "Bank / Online"),
    ],
    string="Source Type")

    journal_id = fields.Many2one(
        "account.journal",
        string="Bank"
    )

    bank_account_id = fields.Many2one('res.partner.bank',related="journal_id.bank_account_id",string="Bank Account Number")

    allowed_payment_mode_ids = fields.Many2many(
    "account.payment.mode",
    compute="_compute_allowed_payment_modes",
    string="Allowed Payment Modes",
    )

    transfer_status = fields.Selection([
        ('pending', 'Pending Transfer'),
        ('transferred', 'Transferred'),
    ], string='Transfer Status', default='pending', copy=False)

    is_source_of_fund_zero_balance = fields.Boolean(
        string="Source of Fund Zero Balance",
        compute="_compute_is_source_of_fund_zero_balance",
    )

    transfer_move_id = fields.Many2one(
        'account.move',
        string='Transfer Journal Entry',
        readonly=True,
        copy=False,
    )

    cheque_number = fields.Char(string="Cheque Number")
    external_ref_number = fields.Char(string="External Ref No.")
    invoice_number = fields.Char(string="Invoice Number")

    payment_mode_domain = fields.Char(
    compute="_compute_payment_mode_domain",
    )

    deposit_journal_id = fields.Many2one("account.journal", string="Deposit Bank",compute="_compute_deposit_journal_id", store=True, readonly=False,tracking=True, copy=False)
    journal_type = fields.Selection(related="journal_id.type")
    deposit_bank_account_id = fields.Many2one(
        "res.partner.bank", related="deposit_journal_id.bank_account_id",
        string="Deposit Account No.", store=True,
    )
    deposit_id = fields.Many2one(
        "revenue.bank.deposit", string="Bank Deposit",
        readonly=True, copy=False, tracking=True, index=True,
    )
    deposit_status = fields.Selection(
        [
         ("not_deposited", "Not Deposited"),
         ("partially_deposited", "Partially Deposited"),
         ("deposited", "Deposited")],
        string="Deposit Status", compute="_compute_deposit_status", store=True,tracking=True,
    )

    cheque_description = fields.Text(string="Cheque Description", tracking=True,copy=False,translate=True,)


    line_ids = fields.One2many("revenue.receipt.line", "receipt_id", string="Revenue Lines", copy=True)

    
    @api.depends("line_ids.amount")
    def _compute_amount(self):
        for record in self:
            record.amount = sum(record.line_ids.mapped("amount"))

    
    @api.constrains('cheque_number', 'payment_mode_id')
    def _check_unique_cheque_number(self):
        for record in self:
            if not record.cheque_number or record.payment_category != 'cheque':
                continue

            duplicate = self.search([
                ('id', '!=', record.id),
                ('cheque_number', '=', record.cheque_number),
                ('payment_mode_id.payment_category', '=', 'cheque'),
            ], limit=1)

            if duplicate:
                raise ValidationError(
                    _("Cheque number '%s' already exists in receipt '%s'.")
                    % (record.cheque_number, duplicate.name)
                )

    @api.depends("source_type")
    def _compute_payment_mode_domain(self):
        for record in self:
            if record.source_type == "treasury":
                record.payment_mode_domain = "[('payment_category', 'in', ['cash', 'cheque'])]"
            else:
                record.payment_mode_domain = "[]"

    @api.depends(
        "segment1",
        "segment2",
        "segment3",
        "segment4",
        "segment5",
        "segment6",
        "segment7",
        "segment8",
        "segment9",
        "segment10",
    )
    def _compute_is_source_of_fund_zero_balance(self):
        for record in self:
            record.is_source_of_fund_zero_balance = False

            for i in range(1, 11):
                segment = getattr(record, f"segment{i}")

                if (
                    segment
                    and segment.plan_id
                    and segment.plan_id.source_of_fund
                ):
                    record.is_source_of_fund_zero_balance = segment.is_zero_balance
                    break

    @api.depends("journal_id")
    def _compute_allowed_payment_modes(self):
        for record in self:
            if record.journal_id:
                record.allowed_payment_mode_ids = record.journal_id.allowed_payment_mode_ids
            else:
                record.allowed_payment_mode_ids = [(5, 0, 0)]

    @api.constrains("amount")
    def _check_amount_positive(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(
                    #_("Amount must be greater than zero.")
                    _("Add at least one revenue line with an amount greater than zero.")
                )

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        # Process both form and list views
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

            try:
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes) else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set("invisible", "1")
                    node.set("column_invisible", "1")

                    try:
                        modifiers = json.loads(node.get("modifiers") or "{}")
                    except Exception:
                        modifiers = {}

                    modifiers['invisible'] = True
                    modifiers["column_invisible"] = True
                    node.set("modifiers", json.dumps(modifiers))
                    continue

                # Show active segment
                node.attrib.pop("invisible", None)
                node.attrib.pop("column_invisible", None)

                try:
                    modifiers = json.loads(node.get("modifiers") or "{}")
                except Exception:
                    modifiers = {}

                modifiers.pop("invisible", None)
                modifiers.pop("column_invisible", None)
                node.set("modifiers", json.dumps(modifiers))

                # Dynamic label
                node.set("string", plan.name or field_name.capitalize())

                # Domain only applies to form view
                if view_type == "form":
                    allowed_field = f"allowed_{field_name}_ids"
                    allowed_values = getattr(
                        user,
                        allowed_field,
                        self.env["account.analytic.account"]
                    )
                    allowed_ids = allowed_values.ids

                    if allowed_ids:
                        node.set(
                            "domain",
                            f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]"
                        )
                    else:
                        node.set(
                            "domain",
                            f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
                        )

            view_meta["arch"] = etree.tostring(arch, encoding="unicode")

        return res

    # ---------------------------------------------------------
    # ONCHANGE
    # ---------------------------------------------------------

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        """Populate TIN from the selected payer."""
        for record in self:
            record.tin = record.partner_id.vat or False

    @api.onchange("journal_id")
    def _onchange_journal_id(self):
        for record in self:
            if record.payment_mode_id.payment_category == "cheque":
                record.cheque_status = "pending"
            else:
                record.cheque_status = False

    # ---------------------------------------------------------
    # COMPUTE
    # ---------------------------------------------------------

    @api.depends("amount", "currency_id")
    def _compute_amount_in_words(self):
        for record in self:
            if record.amount and record.currency_id:
                record.amount_in_words = record.currency_id.amount_to_text(
                    record.amount
                )
            else:
                record.amount_in_words = False

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env["ir.sequence"]

        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    sequence.next_by_code("revenue.receipt")
                    or _("New")
                )

            payment_mode_id = vals.get("payment_mode_id")
            if payment_mode_id:
                payment_mode = self.env["account.payment.mode"].browse(payment_mode_id)

                if payment_mode.payment_category == "cheque":
                    vals["cheque_status"] = "pending"

        records = super().create(vals_list)

        records._generate_qr_code()

        return records
    


    # --- code commented (m2on revenue account) ---#

    #def _create_journal_entry(self):
        #for record in self:
            #if record.move_id:
            #    continue

            # Cheque: no entry at approval; entry is created when the cheque is cleared
            #if record.payment_category == "cheque":
            #    continue

            #if not record.journal_id:
            #    raise ValidationError(_("Please select a Journal."))

            #if not record.revenue_account_id:
            #    raise ValidationError(_("Please select a Revenue Account."))

            #debit_account = record.journal_id.default_account_id
            #if not debit_account:
            #    raise ValidationError(
            #        _("Please configure a default account on journal '%s'.")
            #        % record.journal_id.display_name
            #   )

            #if not record.currency_id:
            #    raise ValidationError(_("Please select a Currency."))

            #if record.amount <= 0:
            #    raise ValidationError(_("Amount must be greater than zero."))

            #company = record.journal_id.company_id
            #company_currency = company.currency_id
            #receipt_currency = record.currency_id

            #exchange_rate = receipt_currency._get_conversion_rate(
            #    receipt_currency,
            #    company_currency,
            #    company,
            #    record.date,
            #)

            #move_vals = {
            #    "move_type": "entry",
            #    "date": record.date,
            #    "treasury_type": record.journal_id.treasury_type,
            #    "journal_id": record.journal_id.id,
            #    "ref": record.name,
            #    "partner_id": record.partner_id.id,
            #    "exchange_rate": exchange_rate,
            #    "currency_id": receipt_currency.id,
            #    "amount": record.amount,
            #    "line_ids": [
            #        (0, 0, {
            #            "name": record.description or record.name,
            #            "account_id": debit_account.id,
            #            "partner_id": record.partner_id.id,
            #            "currency_id": receipt_currency.id,
            #            "amount_currency": record.amount,
            #            "debit": record.amount,
            #            "credit": 0.0,
            #        }),
            #        (0, 0, {
            #            "name": record.description or record.name,
            #            "account_id": record.revenue_account_id.id,
            #            "partner_id": record.partner_id.id,
            #            "currency_id": receipt_currency.id,
            #            "amount_currency": -record.amount,
            #            "debit": 0.0,
            #            "credit": record.amount,
            #        }),
            #    ],
            #}

            # Pass all segments from Revenue Receipt to Journal Entry
            #for i in range(1, 11):
            #    segment = getattr(record, f"segment{i}", False)
            #    if segment:
            #        move_vals[f"segment{i}"] = segment.id

            #move = self.env["account.move"].create(move_vals)

            #move.action_post()

            #record.move_id = move.id

    def action_open_cheque_status_wizard(self):
        receipts = self.filtered(
            lambda r: r.state == "approved"
            and r.payment_category == "cheque"
            and r.cheque_status == "deposited_not_cleared"
        )
        if not receipts:
            raise UserError(_("Select approved cheque receipts with Cheque Status 'Deposited Not Cleared'."))

        wizard = self.env["revenue.cheque.status.wizard"].create({
            "receipt_ids": [Command.set(receipts.ids)],
        })
        wizard._generate_template()
        return {
            "type": "ir.actions.act_window",
            "name": _("Cheque Export / Import"),
            "res_model": "revenue.cheque.status.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }
        
    def write(self, vals):
        # Set cheque status when payment mode changes
        if "payment_mode_id" in vals:
            payment_mode = self.env["account.payment.mode"].browse(
                vals["payment_mode_id"]
            )

            if payment_mode and payment_mode.payment_category == "cheque":
                vals["cheque_status"] = "pending"
            else:
                vals["cheque_status"] = False

        res = super().write(vals)

        if vals.get("state") == "approved":
            for record in self:
                record._create_journal_entry()

        return res

    # ---------------------------------------------------------
    # CHEQUE ACTIONS
    # ---------------------------------------------------------

    def action_bank_cheque(self):
        # CHANGED: cheques are banked only through a Cheque Bank Deposit
        raise ValidationError(
            _("Cheques are banked through a Cheque Bank Deposit.")
        )

    def action_clear_cheque(self):
        # CHANGED: clearing a cheque posts Dr Bank / Cr Revenue
        for record in self:
            if record.cheque_status != "banked":
                raise ValidationError(
                    _("Only banked cheques can be cleared.")
                )

            if record.source_type == "treasury":
                if not record.deposit_id or record.deposit_id.state != "approved":
                    raise ValidationError(
                        _("Cheque %s must be in an approved cheque deposit before clearing.")
                        % record.name
                    )
                if not record.move_id:
                    record._create_cheque_revenue_entry()

            record.cheque_status = "cleared"

    def action_bounce_cheque(self):
        # No entry: revenue was never booked for the cheque
        for record in self:
            if record.cheque_status != "banked":
                raise ValidationError(
                    _("Only banked cheques can be bounced.")
                )

            record.cheque_status = "bounced"

    # ---- code commented w(m2on revenue acnt) ---- #
    #def _create_cheque_revenue_entry(self):
    #    # NEW: cheque cleared -> Dr Bank (deposit bank) / Cr Revenue
        #self.ensure_one()
        #bank_journal = self.deposit_id.bank_journal_id
        #debit_account = bank_journal.default_account_id

        #if not debit_account:
        #    raise ValidationError(
        #        _("Please configure a default account on journal '%s'.")
        #        % bank_journal.display_name
        #    )
        #if not self.revenue_account_id:
        #    raise ValidationError(_("Please select a Revenue Account."))

        #date = fields.Date.context_today(self)
        #company = bank_journal.company_id
        #exchange_rate = self.currency_id._get_conversion_rate(
        #    self.currency_id, company.currency_id, company, date
        #)

        #move_vals = {
        #    "move_type": "entry",
        #    "date": date,
        #    "treasury_type": bank_journal.treasury_type,
        #    "journal_id": bank_journal.id,
        #    "ref": "%s / %s" % (self.name, self.cheque_number or ""),
        #    "partner_id": self.partner_id.id,
        #    "exchange_rate": exchange_rate,
        #    "currency_id": self.currency_id.id,
        #    "amount": self.amount,
        #    "line_ids": [
        #        Command.create({
        #            "name": self.description or self.name,
        #            "account_id": debit_account.id,
        #            "partner_id": self.partner_id.id,
        #            "currency_id": self.currency_id.id,
        #            "amount_currency": self.amount,
        #            "debit": self.amount,
        #            "credit": 0.0,
        #        }),
        #        Command.create({
        #            "name": self.description or self.name,
        #            "account_id": self.revenue_account_id.id,
        #            "partner_id": self.partner_id.id,
        #            "currency_id": self.currency_id.id,
        #            "amount_currency": -self.amount,
        #            "debit": 0.0,
        #            "credit": self.amount,
        #        }),
        #    ],
        #}

        #for i in range(1, 11):
        #    segment = getattr(self, f"segment{i}", False)
        #    if segment:
        #        move_vals[f"segment{i}"] = segment.id

        #move = self.env["account.move"].create(move_vals)
        #move.action_post()
        #self.move_id = move.id

    # ---------------------------------------------------------
    # QR CODE
    # ---------------------------------------------------------

    def _generate_qr_code(self):
        for record in self:
            if not record.name:
                continue

            qr_data = (
                f"Receipt No: {record.name}\n"
                f"Payer: {record.partner_id.name}\n"
                f"Organization: {record.segment1.display_name or ''}\n"
                f"Date: {record.date}\n"
                f"Amount: {record.amount}"
            )

            qr = qrcode.QRCode(
                version=1,
                box_size=8,
                border=2,
            )
            qr.add_data(qr_data)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white")

            buffer = BytesIO()
            img.save(buffer, format="PNG")

            record.qr_code = base64.b64encode(buffer.getvalue())

    def action_view_journal_entry(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Journal Entry"),
            "res_model": "account.move",
            "view_mode": "form",
            "res_id": self.move_id.id,
            "target": "current",
        }

    def _check_payer_validity(self):
        for rec in self:
            partner = rec.partner_id

            if not partner:
                raise UserError(_("Please select a Payer."))

            # Payer must be approved
            if partner.state != 'approved':
                raise UserError(
                    _("Payer '%s' is not approved.")
                    % partner.display_name
                )

            # Payer cannot be a lending agency
            if partner.is_lending_agencies:
                raise UserError(
                    _("Payer '%s' is a Lending Agency and cannot be used.")
                    % partner.display_name
                )

            # Validity dates are mandatory
            if not partner.valid_from:
                raise UserError(
                    _("Valid From date is not configured for Payer '%s'.")
                    % partner.display_name
                )

            if not partner.valid_to:
                raise UserError(
                    _("Valid To date is not configured for Payer '%s'.")
                    % partner.display_name
                )

            # Receipt date is mandatory
            if not rec.date:
                raise UserError(
                    _("Receipt Date is required.")
                )

            # Receipt date must be within validity period
            if rec.date < partner.valid_from:
                raise UserError(
                    _("Payer '%s' is not valid for the Receipt Date.")
                    % partner.display_name
                )

            if rec.date > partner.valid_to:
                raise UserError(
                    _("Payer '%s' is not valid for the Receipt Date.")
                    % partner.display_name
                )

        return True

    @api.model
    def _cron_create_zero_balance_transfer(self):

        # ---------------------------------------------------------
        # Find all eligible receipts
        # ---------------------------------------------------------
        receipts = self.search([
            ('state', '=', 'approved'),
            ('source_type', '=', 'treasury'),
            ('transfer_status', '=', 'pending'),
        ])

        for receipt in receipts:

            if (
                receipt.payment_mode_id
                and receipt.payment_mode_id.payment_category == 'cheque'
                and receipt.cheque_status != 'cleared'
            ):
                continue

            # -----------------------------------------------------
            # Find Source of Fund analytic account dynamically
            # -----------------------------------------------------
            source_of_fund_account = False

            for i in range(1, 11):
                segment = getattr(
                    receipt,
                    f"segment{i}",
                    False
                )

                if (
                    segment
                    and segment.plan_id
                    and segment.plan_id.source_of_fund
                ):
                    source_of_fund_account = segment
                    break

            # -----------------------------------------------------
            # No Source of Fund segment found
            # -----------------------------------------------------
            if not source_of_fund_account:
                continue

            # -----------------------------------------------------
            # Source of Fund must have zero balance
            # -----------------------------------------------------
            if not source_of_fund_account.is_zero_balance:
                continue

            # -----------------------------------------------------
            # CHANGED: Source journal
            #   Cash   : must be fully deposited -> deposit bank
            #   Cheque : cleared -> entry posted on deposit bank
            # -----------------------------------------------------
            if receipt.payment_category == "cash":
                if receipt.deposit_status != "deposited":
                    continue
                source_journal = receipt.deposit_id.bank_journal_id
            else:
                if not receipt.move_id:
                    continue
                source_journal = receipt.move_id.journal_id

            # -----------------------------------------------------
            # Find Central Treasury Journal
            # -----------------------------------------------------
            central_journal = self.env['account.journal'].search([
                ('is_treasury', '=', True),
                ('company_id', '=', self.env.company.id),
            ], limit=1)

            if not central_journal:
                raise UserError(
                    _("No Central Journal is configured for company %s.")
                    % receipt.company_id.display_name
                )

            # -----------------------------------------------------
            # Central Journal Default Account
            # -----------------------------------------------------
            if not central_journal.default_account_id:
                raise UserError(
                    _("No default account is configured on Central "
                      "Journal %s.")
                    % central_journal.display_name
                )

            # -----------------------------------------------------
            # Source Journal Default Account
            # -----------------------------------------------------
            source_account = source_journal.default_account_id

            if not source_account:
                raise UserError(
                    _("No default account is configured on journal %s.")
                    % source_journal.display_name
                )

            # -----------------------------------------------------
            # Transfer Amount
            # -----------------------------------------------------
            amount = receipt.amount

            if amount <= 0:
                raise UserError(
                    _("Transfer amount must be greater than zero for %s.")
                    % receipt.display_name
                )

            # -----------------------------------------------------
            # Prepare Transfer Move Values
            # -----------------------------------------------------
            transfer_vals = {
                'move_type': 'entry',
                'journal_id': central_journal.id,
                'date': fields.Date.context_today(receipt),
                'partner_id': receipt.partner_id.id,
                'ref': _('Fund Transfer - %s') % receipt.display_name,
            }

            # -----------------------------------------------------
            # Copy ALL segments from receipt
            # -----------------------------------------------------
            for i in range(1, 11):
                segment = getattr(
                    receipt,
                    f'segment{i}',
                    False
                )

                if segment:
                    transfer_vals[f'segment{i}'] = segment.id

            # -----------------------------------------------------
            # Transfer Journal Entry Lines
            # -----------------------------------------------------
            transfer_vals['line_ids'] = [
                Command.create({
                    'account_id': central_journal.default_account_id.id,
                    'debit': amount,
                    'credit': 0.0,
                    'name': _('Transfer to Central Treasury'),
                }),
                Command.create({
                    'account_id': source_account.id,
                    'debit': 0.0,
                    'credit': amount,
                    'name': _('Transfer from %s') % source_journal.name,
                }),
            ]

            # -----------------------------------------------------
            # Create Transfer Journal Entry
            # -----------------------------------------------------
            transfer_move = self.env['account.move'].create(
                transfer_vals
            )

            # -----------------------------------------------------
            # Post Transfer Journal Entry
            # -----------------------------------------------------
            transfer_move.action_post()

            # -----------------------------------------------------
            # Mark Receipt as Transferred
            # -----------------------------------------------------
            receipt.write({
                'transfer_move_id': transfer_move.id,
                'transfer_status': 'transferred',
            })

        return True

    def action_view_transfer_entry(self):
        self.ensure_one()
        if not self.transfer_move_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Transfer Journal Entry'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.transfer_move_id.id,
            'target': 'current',
        }

    def unlink(self):
        raise UserError(_("Revenue Receipts cannot be deleted!"))

    # ---------------------------------------------------------
    # BANK DEPOSIT
    # ---------------------------------------------------------

    @api.depends("journal_id")
    def _compute_deposit_journal_id(self):
        for record in self:
            if record.journal_id.type == "bank":
                record.deposit_journal_id = record.journal_id

    def _requires_bank_deposit(self):
        self.ensure_one()
        return (self.source_type == "treasury"
                and self.payment_mode_id.payment_category in ("cash", "cheque"))

    @api.depends("source_type", "payment_mode_id.payment_category",
             "deposit_id.state", "deposit_id.amount_paid")
    def _compute_deposit_status(self):
        # Split the deposited amount ONCE per deposit, oldest receipt first
        deposited_map = {}
        for dep in self.mapped("deposit_id").filtered(lambda d: d.state == "approved"):
            remaining = dep.amount_paid
            for rec in dep.receipt_ids.sorted(lambda r: (r.date, r.id)):
                take = max(min(rec.amount, remaining), 0.0)
                deposited_map[rec.id] = take
                remaining -= take

        for record in self:
            # if not record._requires_bank_deposit():
            #     record.deposit_status = "not_required"
            #     continue
            if not record.deposit_id or record.deposit_id.state != "approved":
                record.deposit_status = "not_deposited"
                continue

            cur = record.currency_id
            deposited = deposited_map.get(record.id, 0.0)
            if cur.is_zero(deposited):
                record.deposit_status = "not_deposited"
            elif cur.compare_amounts(deposited, record.amount) >= 0:
                record.deposit_status = "deposited"
            else:
                record.deposit_status = "partially_deposited"

    def action_view_bank_deposit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bank Deposit"),
            "res_model": "revenue.bank.deposit",
            "res_id": self.deposit_id.id,
            "view_mode": "form",
            "target": "current",
        }
    



    def _prepare_move_vals(self, journal, date, ref, reverse=False):
        self.ensure_one()

        bank_account = journal.default_account_id
        if not bank_account:
            raise ValidationError(
                _("Please configure a default account on journal '%s'.")
                % journal.display_name
            )
        if not self.line_ids:
            raise ValidationError(_("Please add at least one revenue line."))
        if self.line_ids.filtered(lambda l: not l.revenue_account_id):
            raise ValidationError(_("Every line needs a Revenue Account."))
        if not self.currency_id:
            raise ValidationError(_("Please select a Currency."))

        company = journal.company_id
        exchange_rate = self.currency_id._get_conversion_rate(
            self.currency_id, company.currency_id, company, date
        )
        total = sum(self.line_ids.mapped("amount"))
        label = self.description or self.name
        if reverse:
            label = _("Refund - %s") % label

        def _line(account, amount, is_debit):
            return Command.create({
                "name": label,
                "account_id": account.id,
                "partner_id": self.partner_id.id,
                "currency_id": self.currency_id.id,
                "amount_currency": amount if is_debit else -amount,
                "debit": amount if is_debit else 0.0,
                "credit": 0.0 if is_debit else amount,
            })

        # Receipt: Dr bank (total) / Cr each revenue line
        # Refund : Cr bank (total) / Dr each revenue line
        line_cmds = [_line(bank_account, total, not reverse)]
        for line in self.line_ids:
            line_cmds.append(_line(line.revenue_account_id, line.amount, reverse))

        move_vals = {
            "move_type": "entry",
            "date": date,
            "treasury_type": journal.treasury_type,
            "journal_id": journal.id,
            "ref": ref,
            "partner_id": self.partner_id.id,
            "exchange_rate": exchange_rate,
            "currency_id": self.currency_id.id,
            "amount": total,
            "line_ids": line_cmds,
        }
        for i in range(1, 11):
            segment = getattr(self, f"segment{i}", False)
            if segment:
                move_vals[f"segment{i}"] = segment.id
        return move_vals
    

    def _create_journal_entry(self):
        for record in self:
            if record.move_id:
                continue
            if record.payment_category == "cheque":
                continue
            if not record.journal_id:
                raise ValidationError(_("Please select a Journal."))

            move = self.env["account.move"].create(
                record._prepare_move_vals(record.journal_id, record.date, record.name)
            )
            move.action_post()
            record.move_id = move.id

    def _create_cheque_revenue_entry(self):
        self.ensure_one()
        journal = self.deposit_id.bank_journal_id
        move = self.env["account.move"].create(
            self._prepare_move_vals(
                journal,
                fields.Date.context_today(self),
                "%s / %s" % (self.name, self.cheque_number or ""),
            )
        )
        move.action_post()
        self.move_id = move.id