from odoo import api, models, Command, fields,_
from odoo.exceptions import ValidationError,UserError
from odoo.tools import float_compare

_INVOICE_TYPES = ("out_invoice", "in_invoice", "out_refund", "in_refund")

class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move","auth.document.mixin"]

    bill_type_id = fields.Many2one('bill.type',string="Bill Type")
    bill_type = fields.Selection(
        related='bill_type_id.bill_type',
        store=True
    )
    beneficiary_type = fields.Char(
        string="Beneficiary Type",
        readonly=True
    )
    
    beneficiary_id_ref = fields.Char(
        string="Beneficiary ID",
        readonly=True
    )

    tin = fields.Char(
        string="TIN",
        readonly=True
    )

    beneficiary_type_id = fields.Many2one(
        'beneficiary.type',
        string="Beneficiary Type",
        readonly=True
    )
    advance_category_id = fields.Many2one(
        'advance.category',
        string="Advance Category",
        readonly=True
    )

    # Bank Details
    bank_account_number = fields.Char(
        string="Bank Account Number",
        readonly=True
    )

    bank_name = fields.Char(
        string="Bank Name",
        readonly=True
    )

    bank_code = fields.Char(
        string="Bank Code",
        readonly=True
    )

    branch_name = fields.Char(
        string="Branch Name",
        readonly=True
    )

    branch_code = fields.Char(
        string="Branch Code",
        readonly=True
    )

    branch_location = fields.Char(
        string="Branch Location/Address",
        readonly=True
    )

    account_type = fields.Char(
        string="Account Type",
        readonly=True
    )
    
    advance_total = fields.Monetary(
        string="Advance Amount",
        currency_field="currency_id",
        compute="_compute_advance_total",
        store=True,
    )
    advance_consumed_amount = fields.Monetary(
        string="Advance Consumed",
        currency_field="currency_id",
        readonly=True,
        copy=False,
        default=0.0,
    )
    advance_remaining = fields.Monetary(
        string="Advance Remaining",
        currency_field="currency_id",
        compute="_compute_advance_remaining",
        store=True,
    )
    contract_id = fields.Many2one(
        "purchase.order",
        string="Contract / PO",
        help="For Selecting Purchase Order For Line Advance",
        copy=False,     
    )
    contract_doc_type_id = fields.Selection(
        related="contract_id.document_type",
        string="Contract Document Type",
    )
    
    related_purchase_id = fields.Many2one(
        'purchase.order',
        compute='_compute_related_purchase_id',
        store=False
    )

   
    milestone_id = fields.Many2one(
    'purchase.payment.milestone',
    string='Payment Milestone',
    domain="[('purchase_id', '=', contract_id), ('remaining_milestone_balance', '>', 0)]",
    # domain="[('purchase_id', '=', contract_id), ('state', 'in', ['draft', 'pending'])]"
    )


    advance_bill_id = fields.Many2one(
        "account.move",
        string="Advance Bill",
        domain="""
            [
                ('move_type', '=', 'in_invoice'),
                ('state', '=', 'posted'),
                ('advance_total', '>', 0),
                ('advance_remaining', '>', 0),
                ('contract_id', '=', False),
                ('partner_id', '=', partner_id),
                ('segment1', '=', segment1),
            ]
        """,
        
    )
   
    advance_bill_ids = fields.Many2many(
        'account.move',
        'account_move_advance_rel',   # relation table
        'move_id',                    # current model column
        'advance_bill_id',            # target model column
        string='Advance Bills',
        domain="""
            [
                ('move_type', '=', 'in_invoice'),
                ('state', '=', 'posted'),
                ('advance_total', '>', 0),
                ('advance_remaining', '>', 0),
                ('contract_id', '=', False),
                ('bill_type','!=','contract_advance_bill'),
                ('partner_id', '=', partner_id),
                ('segment1', '=', segment1),
            ]
        """,
        help="Advance bills linked for this non-contract matching organization."
    )

    bill_tax_source_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Source Vendor Bill",
        copy=False,
        readonly=True,
        index=True,
        ondelete="restrict",
    )

    bill_tax_voucher_id = fields.Many2one(
        comodel_name="account.move",
        string="Bill Tax Voucher",
        copy=False,
        readonly=True,
        index=True,
        ondelete="restrict",
    )

    bill_tax_voucher_count = fields.Integer(
        string="Tax Vouchers",
        compute="_compute_bill_tax_voucher_count",
    )
    tax_paid = fields.Boolean(string='Tax Paid', copy=False, tracking=True)
    tax_reference_number = fields.Char(string='Tax Reference Number', copy=False, tracking=True)
    # account.move
    accounting_entry_line_ids = fields.Many2many(
        'account.move.line', compute='_compute_accounting_entry_line_ids',
        string='Accounting Entries')
    bill_claim_type = fields.Many2one('bill.claim.type', string="Claim Type")

    def _get_accounting_entry_moves(self):
        """Cash basis entries and payment entries that belong to this bill."""
        self.ensure_one()
        cash_basis = self.env['account.move'].search([
            ('tax_cash_basis_origin_move_id', '=', self.id),
            ('state', '=', 'posted'),
        ])
        term_lines = self.line_ids.filtered(
            lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable'))
        partials = term_lines.matched_debit_ids | term_lines.matched_credit_ids
        reconciled = (partials.debit_move_id | partials.credit_move_id).move_id - self
        payments = reconciled.filtered(
            lambda m: m.state == 'posted'
            and (getattr(m, 'origin_payment_id', False) or getattr(m, 'payment_id', False)))
        return cash_basis, payments

    @api.depends('state', 'line_ids.matched_debit_ids', 'line_ids.matched_credit_ids')
    def _compute_accounting_entry_line_ids(self):
        Line = self.env['account.move.line']
        for move in self:
            if not move.id or move.state != 'posted' or not move.is_invoice(include_receipts=True):
                move.accounting_entry_line_ids = Line
                continue
            cash_basis, payments = move._get_accounting_entry_moves()
            lines = (cash_basis | payments).line_ids.filtered(
                lambda l: not l.account_id.system_defined)
            move.accounting_entry_line_ids = lines.sorted(
                key=lambda l: (0 if l.move_id in cash_basis else 1,
                            l.move_id.date, l.move_id.id, l.id))

    @api.onchange('bill_type_id')
    def _onchange_bill_type_tax_paid(self):
        for move in self:
            if move.bill_type_id.bill_type in (
                'smart_cash_request_bill', 'smart_cash_request_settlement_bill'
            ):
                move.tax_paid = False
                move.tax_reference_number = False

    @api.onchange('tax_paid')
    def _onchange_tax_paid(self):
        for move in self:
            if not move.tax_paid:
                move.tax_reference_number = False

    @api.constrains('tax_paid', 'tax_reference_number')
    def _check_tax_reference_number(self):
        for move in self:
            if move.tax_paid and not (move.tax_reference_number or '').strip():
                raise ValidationError(_(
                    "Tax Reference Number is required when Tax Paid is enabled."))

    @api.depends("company_id", "company_id.enable_bill_tax_control")
    def _compute_bill_tax_voucher_count(self):
        for move in self:
            if (
                move.move_type == "in_invoice"
                and move.company_id.enable_bill_tax_control
            ):
                move.bill_tax_voucher_count = self.env["account.move"].search_count([
                    ("bill_tax_source_move_id", "=", move.id),
                    ("move_type", "=", "entry"),
                ])
            else:
                move.bill_tax_voucher_count = 0

    def _get_bill_deduction_taxes(self):
        return self.env['account.tax'].search(
            [('bill_deduction_tax_id', '!=', False)]).bill_deduction_tax_id

    def _get_bill_tax_amount(self):
        """Amount withheld = the deduction tax lines of this bill."""
        self.ensure_one()
        if self.move_type != "in_invoice":
            return 0.0
        deductions = self._get_bill_deduction_taxes()
        return sum(
            abs(line.balance)
            for line in self.line_ids.filtered(lambda l: l.tax_line_id in deductions)
        )

    def _apply_bill_tax_deduction(self):
        self.ensure_one()
        # remove the negative product line left by the old method (if any)
        legacy = self.invoice_line_ids.filtered("is_bill_tax_line")
        if legacy:
            legacy.with_context(check_move_validity=False).unlink()

        for line in self.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            wanted = self.env['account.tax']
            for tax in line.tax_ids.filtered(lambda t: t.amount > 0):
                wanted |= tax._get_bill_deduction_tax()
            current = line.tax_ids & wanted
            if current:
                line.tax_ids = [Command.unlink(t.id) for t in current]
            line.tax_ids = [Command.link(t.id) for t in wanted]

    def _remove_bill_tax_deduction(self):
        """Tax Paid was ticked: take the deduction back out and drop a draft voucher."""
        self.ensure_one()
        deductions = self._get_bill_deduction_taxes()
        for line in self.invoice_line_ids.filtered(lambda l: l.tax_ids & deductions):
            line.tax_ids = [Command.unlink(t.id) for t in line.tax_ids & deductions]
        vouchers = self.env["account.move"].search([
            ("bill_tax_source_move_id", "=", self.id), ("move_type", "=", "entry")])
        if vouchers.filtered(lambda m: m.state != 'draft'):
            raise UserError(_("A tax voucher already exists for this bill; Tax Paid cannot be enabled."))
        vouchers.unlink()



    def _create_bill_tax_voucher(self):
        self.ensure_one()
        company = self.company_id
        if (self.move_type != "in_invoice" or not company.enable_bill_tax_control
                or self.tax_paid):
            return self.env["account.move"]

        existing = self.env["account.move"].search([
            ("bill_tax_source_move_id", "=", self.id), ("move_type", "=", "entry")], limit=1)
        if existing and existing.state != 'draft':     
            return existing

        tax_amount = self._get_bill_tax_amount()
        if not tax_amount:
            existing.unlink()                            
            return self.env["account.move"]

        tax_product = company.bill_tax_product_id
        if not tax_product:
            raise UserError(_("Please configure the Bill Tax Product in the company settings."))

        accounts = tax_product.product_tmpl_id.with_company(company).get_product_accounts()
        tax_account = accounts['expense']       # debit
        revenue_account = accounts['income']    # credit
        if not tax_account:
            raise UserError(_("Please configure the Expense Account on the product %s.",
                            tax_product.display_name))
        if not revenue_account:
            raise UserError(_("Please configure the Income Account on the product %s.",
                            tax_product.display_name))

        journal = self.journal_id
        if not journal or journal.company_id != company:
            raise UserError(_("Please configure a valid journal for the vendor bill."))

        # organization of the bill on the Tax Liability line
        analytic = {str(self.segment1.id): 100} if self.segment1 else False
        line_vals = [
            (0, 0, {
                "name": _("Tax Liability - %s") % self.name,
                "partner_id": self.partner_id.id,
                "account_id": tax_account.id,
                "debit": tax_amount, "credit": 0.0,
                "analytic_distribution": analytic,
            }),
            (0, 0, {
                "name": _("Bill Tax Revenue - %s") % self.name,
                "partner_id": self.partner_id.id,
                "account_id": revenue_account.id,
                "debit": 0.0, "credit": tax_amount,
            }),
        ]
        vals = {
            "date": self.date or fields.Date.context_today(self),
            "ref": _("Bill Tax Voucher - %s") % self.name,
            "partner_id": self.partner_id.id,
            "segment1": self.segment1.id,
        }
        if existing:    # draft voucher from an earlier submission: refresh it
            existing.write({**vals, "line_ids": [(5, 0, 0)] + line_vals})
            return existing
        return self.env["account.move"].create({
            **vals,
            "move_type": "entry",
            "journal_id": journal.id,
            "company_id": company.id,
            "bill_tax_source_move_id": self.id,
            "line_ids": line_vals,
        })

    # def _add_bill_tax_product_line(self, tax_amount):
    #     """Add a negative tax-product line to the vendor bill."""
    #     self.ensure_one()

    #     company = self.company_id

    #     if (
    #         self.move_type != "in_invoice"
    #         or not company.enable_bill_tax_control
    #     ):
    #         return

    #     product = company.bill_tax_product_id
    #     if not product:
    #         raise UserError(_(
    #             "Please configure the Bill Tax Product in the company settings."
    #         ))

    #     # Prevent adding the same tax line multiple times.
    #     existing_line = self.invoice_line_ids.filtered(
    #         lambda line: line.is_bill_tax_line
    #     )
    #     if existing_line:
    #         return

    #     product_accounts = product.property_account_expense_id

    #     account = (
    #         product_accounts
    #         or product.categ_id.property_account_expense_categ_id
    #     )
    #     print(account, "account")

    #     if not account:
    #         raise UserError(_(
    #             "Please configure an expense account on the Bill Tax Product "
    #             "or its product category."
    #         ))

    #     self.with_context(check_move_validity=False).write({
    #         "invoice_line_ids": [
    #             (0, 0, {
    #                 "product_id": product.id,
    #                 "name": _("Tax Deduction - %s") % self.name,
    #                 "quantity": 1.0,
    #                 "price_unit": -abs(tax_amount),
    #                 "account_id": account.id,
    #                 "tax_ids": [(5, 0, 0)],
    #                 "is_bill_tax_line": True,
    #             }),
    #         ],
    #     })  

    def _process_bill_tax_control(self):
        for move in self:
            if move.move_type != "in_invoice" or not move.company_id.enable_bill_tax_control:
                continue
            if move.tax_paid:
                move._remove_bill_tax_deduction()   
                continue
            move._apply_bill_tax_deduction()
            if move._get_bill_tax_amount():
                move._create_bill_tax_voucher()

    def action_view_bill_tax_vouchers(self):
        self.ensure_one()

        if not self.company_id.enable_bill_tax_control:
            return False

        action = {
            "type": "ir.actions.act_window",
            "name": _("Bill Tax Vouchers"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [
                ("bill_tax_source_move_id", "=", self.id),
                ("move_type", "=", "entry"),
            ],
            "context": {
                "default_move_type": "entry",
                "default_journal_id": self.journal_id.id,
                "default_company_id": self.company_id.id,
                "default_bill_tax_source_move_id": self.id,
            },
        }

        return action        
            
        
        
    # @api.onchange("advance_bill_id")
    # def _onchange_advance_bill_id(self):

    #     if not self.advance_bill_id:
    #         return

    #     advance_product = self.company_id.advance_product_id

    #     if not advance_product:
    #         raise ValidationError(
    #             "Configure Advance Product in company."
    #         )

    #     # remove existing advance lines
    #     existing_lines = self.invoice_line_ids.filtered(
    #         lambda l: l.product_id == advance_product
    #     )

    #     self.invoice_line_ids -= existing_lines

    #     advance = self.advance_bill_id

    #     # create deduction line
    #     line_vals = {
    #         "product_id": advance_product.id,
    #         "name": f"Advance Adjustment - {advance.name}",
    #         "quantity": 1,
    #         "advance_amount":-advance.advance_remaining,
    #         "price_unit": -advance.advance_remaining,
    #         "advance_bill_id": advance.id,
    #     }

    #     self.invoice_line_ids += self.env[
    #         "account.move.line"
    #     ].new(line_vals)

    
    @api.onchange("advance_bill_ids")
    def _onchange_advance_bill_ids(self):

        advance_product = self.company_id.advance_product_id

        # if not advance_product:
        #     raise ValidationError(
        #         "Configure Advance Product in company."
        #     )

        # Remove existing advance adjustment lines
        existing_lines = self.invoice_line_ids.filtered(
            lambda l: l.product_id == advance_product
        )

        self.invoice_line_ids -= existing_lines

        new_lines = self.env['account.move.line']

        for advance in self.advance_bill_ids:

            line_vals = {
                "product_id": advance_product.id,
                "name": f"Advance Adjustment - {advance.name}",
                "quantity": 1,
                "advance_amount": -advance.advance_remaining,
                "price_unit": -advance.advance_remaining,
                "advance_bill_id": advance.id,
            }

            new_lines += self.env['account.move.line'].new(line_vals)

        self.invoice_line_ids |= new_lines

    def _sync_header_segments_from_po_lines(self, po_lines):
        """Copy the segments shared by all given PO lines to the bill header.

        Matches columns by name (segment1..segment10). A segment on which the lines
        disagree is left untouched and returned, because one header value cannot
        describe several lines.
        """
        self.ensure_one()
        conflicts = []
        if not po_lines:
            return conflicts
        for i in range(1, 11):
            fname = f"segment{i}"
            if fname not in self._fields or fname not in po_lines._fields:
                continue
            values = {line[fname].id for line in po_lines}      # {False} when empty
            if len(values) > 1:
                conflicts.append(fname)
                continue
            value = values.pop()
            if value or i != 1:                 # never blank the organization
                self[fname] = value
        return conflicts    

    def _get_po_billed_qty(self, po_lines):
        """Quantity already billed per PO line, counting only approved and posted bills.

        Draft and pending approval bills do not count. The bill being edited is
        excluded, and vendor credit notes reduce the quantity.
        """
        domain = [
            ("purchase_line_id", "in", po_lines.ids),
            ("display_type", "=", "product"),
            ("move_id.state", "in", ["approved", "posted"]),
            ("move_id.move_type", "in", ["in_invoice", "in_refund"]),
        ]
        if self._origin.id:
            domain.append(("move_id", "!=", self._origin.id))
        billed = {}
        for line in self.env["account.move.line"].search(domain):
            sign = -1 if line.move_id.move_type == "in_refund" else 1
            billed[line.purchase_line_id.id] = billed.get(line.purchase_line_id.id, 0.0) + sign * line.quantity
        return billed

    def _fetch_po_lines(self):
        """Contract/PO field holds a plain Purchase Order: fetch its lines to bill."""
        self.ensure_one()
        po = self.contract_id

        # the milestone flow does not apply to a PO
        self.milestone_id = False

        # drop lines that came from a previous PO or milestone, keep manual lines
        self.invoice_line_ids -= self.invoice_line_ids.filtered(
            lambda l: l.display_type == "product" and l.purchase_line_id
        )

        if not self.partner_id:
            self.partner_id = po.partner_id
        if not self.segment1 and po.segment1:
            self.segment1 = po.segment1
        if po.currency_id and self.currency_id != po.currency_id:
            self.currency_id = po.currency_id

        po_lines = po.order_line.filtered(lambda l: not l.display_type and l.product_id)
        billed = self._get_po_billed_qty(po_lines)

        new_lines = self.env["account.move.line"]
        for po_line in po_lines:
            qty = po_line.product_qty - billed.get(po_line.id, 0.0)
            if qty <= 0:
                continue                      # already billed on approved/posted bills
            vals = po_line._prepare_account_move_line(self)
            vals["quantity"] = qty            # bill what is left to bill
            new_lines |= self.env["account.move.line"].new(vals)

        if not new_lines:
            return {"warning": {
                "title": _("Nothing to bill"),
                "message": _("All lines of %s are already billed on approved or posted bills.",
                            po.display_name),
            }}

        billed_po_lines = new_lines.mapped("purchase_line_id")
        conflicts = self._sync_header_segments_from_po_lines(billed_po_lines)
        self.invoice_line_ids |= new_lines

        if conflicts:
            plans = self.env["account.analytic.plan"].search([("segments", "in", conflicts)])
            names = ", ".join(plans.mapped("name")) or ", ".join(conflicts)
            return {"warning": {
                "title": _("Different analytic values"),
                "message": _("The Purchase Order lines have different values for: %s.\n"
                            "The bill header cannot hold them all.", names),
            }}

    @api.onchange('contract_id','milestone_id')
    def _onchange_milestone_id(self):
        if self.contract_id.document_type == "po":
            return self._fetch_po_lines()
        milestone = self.milestone_id
        

        if not self.milestone_id:
            return
        if self.invoice_date and milestone.schedule_date:
            if self.invoice_date < milestone.schedule_date:
                raise ValidationError(_(
                    "Bill Date cannot be earlier than Milestone Schedule Date.\n\n"
                    "Schedule Date: %s"
                ) % milestone.schedule_date)
        
    
        advance_product = self.company_id.advance_product_id
        
        # # Check if advance is paid for this contract
        advance_bill = self.env['account.move'].search([
            ('contract_id', '=', self.contract_id.id),
            ('bill_type', '=', 'contract_advance_bill'),
            ('payment_state', '=', 'paid'),
        ], limit=1)

        if advance_bill and advance_bill.advance_remaining > 0.00:
            new_line = self.env['account.move.line'].new({
                'move_id': self._origin.id or False,
                'product_id': advance_product.id,
                'quantity': 1,
                'name': advance_product.name,
            })

            # If you really need to trigger this manually:
        
            new_line._apply_advance_logic(move=self)
        
            self.invoice_line_ids |= new_line
        if milestone and milestone.retention_rate > 0.00:
            
            retention_product = self.env['product.product'].search([
                ('product_tmpl_id.is_retention', '=', True)
            ], limit=1)
            if not retention_product:
                raise UserError(_("Please configure a Retention Product on the company."))

            
            retention_line = self.env['account.move.line'].new({
                'move_id': self._origin.id or False,
                'product_id': retention_product.id,
                'quantity': 1,
                'price_unit': -milestone.retention_amount,
                'name': retention_product.display_name,
            })
            

            self.invoice_line_ids |= retention_line
        for product in milestone.product_ids:

            po_line = milestone.purchase_id.order_line.filtered(
                lambda l: l.product_id == product
            )[:1]
            self._sync_header_segments_from_po_lines(po_line)
    
            product_line = self.env['account.move.line'].new({
                'move_id': self._origin.id or False,
                'product_id': product.id,
                'purchase_line_id': po_line.id,
                'quantity': po_line.product_qty or 1,
                'price_unit': po_line.price_unit or 0.0,
                'name': product.display_name,
                'analytic_distribution': po_line.analytic_distribution,
                'required_completion_certificate': milestone.required_completion_certificate
            })
    
            
    
            self.invoice_line_ids |= product_line
        
        self._apply_milestone_percentage()
        
        
    def _apply_milestone_percentage(self):

        print("=================================non ad line")
    
        percentage = self.milestone_id.percentage
        advance_product = self.company_id.advance_product_id
    
        # Get PO from invoice lines
        po = self.invoice_line_ids.mapped(
            'purchase_line_id.order_id'
        )[:1]
        print("LINES", self.invoice_line_ids)
        for line in self.invoice_line_ids:
            
            print("=============================invoice lines")
            # Skip advance product
            if advance_product and line.product_id == advance_product:
                continue
    
            if not line.product_id:
                continue
    
            po_line = line.purchase_line_id
    
            # fallback match using product
            if not po_line and po:
                po_line = po.order_line.filtered(
                    lambda p: p.product_id == line.product_id
                )[:1]
    
            if not po_line:
                print("NO PO LINE FOUND")
                continue
    
            print("SETTING PRICE", line.product_id.name)
    
            line.update({
                'price_unit': po_line.price_unit * percentage
            })


    @api.onchange("exchange_rate")
    def onchange_exchange_rate(self):
        # Execute the parent onchange
        super().onchange_exchange_rate()

        for move in self:
            for line in move.invoice_line_ids:
                if not line.budget_line_id:
                    continue

                original_balance = line.budget_line_id.balance

                if move.currency_id != move.company_id.currency_id:
                    line.budget_balance = original_balance / (move.exchange_rate or 1.0)
                else:
                    line.budget_balance = original_balance


    @api.depends('purchase_order_name')
    def _compute_related_purchase_id(self):

        for move in self:

            po = self.env['purchase.order'].search([
                ('name', '=', move.purchase_order_name)
            ], limit=1)

            move.related_purchase_id = po.id
    @api.depends(
        "invoice_line_ids.product_id",
        "invoice_line_ids.advance_amount",
        "invoice_line_ids.display_type",
    )
    def _compute_advance_total(self):
        """Advance amount = sum of advance_amount field on advance product lines."""
        advance_product = self.env.company.advance_product_id
        for move in self:
            if not advance_product:
                move.advance_total = 0.0
                continue
            lines = move.invoice_line_ids.filtered(
                lambda l: l.product_id.id == advance_product.id
                and l.display_type not in ("line_section", "line_note")
                and l.advance_amount > 0
            )
            move.advance_total = sum(lines.mapped("advance_amount"))

    @api.depends("advance_total", "advance_consumed_amount")
    def _compute_advance_remaining(self):
        for move in self:
            move.advance_remaining = max(
                0.0,
                (move.advance_total or 0.0) - (move.advance_consumed_amount or 0.0),
            )

    def _get_advance_deduction_lines(self):
        return self.invoice_line_ids.filtered(
            lambda l: l.advance_bill_id
            and l.display_type not in ("line_section", "line_note")
        )
    
    @api.constrains('milestone_id', 'amount_total', 'state', 'currency_id', 'invoice_date')
    def _check_milestone_balance(self):
        """A vendor bill must not exceed the balance still available on its milestone,
        counting every other non-cancelled bill (draft, pending, approved, posted)."""
        # Contract revision moving existing bills to the revised milestones:
        # those bills were already checked when they were entered.
        if self.env.context.get('revision_move_bills'):
            return
        milestone_bills = self.filtered(
            lambda move: move.move_type == 'in_invoice'
            and move.milestone_id
            and move.state != 'cancel'
        )
        if not milestone_bills:
            return

        self._lock_milestones(milestone_bills.milestone_id)

        for bill in milestone_bills:
            milestone = bill.milestone_id
            currency = milestone.currency_id

            amount_used_by_other_bills = milestone._get_committed_amount(excluded_bills=bill)
            bill_amount = milestone._convert_to_milestone_currency(bill, bill.amount_total)
    
            available_balance = milestone.amount - amount_used_by_other_bills
             
            if float_compare(
                bill_amount, available_balance, precision_rounding=currency.rounding
            ) > 0:
                raise ValidationError(_(
                    "This bill exceeds the remaining milestone balance.\n\n"
                    "Milestone: %(milestone)s\n"
                    "Milestone Amount: %(milestone_amount)s\n"
                    "Existing Bills: %(billed_amount)s\n"
                    "Available Balance: %(available_balance)s\n"
                    "Current Bill: %(bill_amount)s",
                    milestone=milestone.display_name,
                    milestone_amount=currency.format(milestone.amount),
                    billed_amount=currency.format(amount_used_by_other_bills),
                    available_balance=currency.format(max(available_balance, 0.0)),
                    bill_amount=currency.format(bill_amount),
                ))

    def _lock_milestones(self, milestones):
        """Serialize concurrent saves on the same milestones, so two users cannot
        both pass the balance check at the same time."""
        self.env.cr.execute(
            """
            SELECT id FROM purchase_payment_milestone
            WHERE id IN %s
            ORDER BY id
            FOR NO KEY UPDATE
            """,
            [tuple(milestones.ids)],
        )

    def action_post(self):
        # ---------------------------------------------------------
        # 1. Validate advance bill deductions BEFORE posting
        # ---------------------------------------------------------
        for move in self:
            if move.move_type not in _INVOICE_TYPES:
                continue

            for line in move._get_advance_deduction_lines():
                src = line.advance_bill_id

                if src.state != "posted":
                    raise UserError(
                        _(
                            "Advance bill '%s' must be posted before it "
                            "can be deducted."
                        )
                        % src.name
                    )

                consume = abs(line.price_subtotal)

                # Optional remaining advance validation
                # if consume > src.advance_remaining + 0.01:
                #     raise UserError(
                #         _(
                #             "Deduction of %(consume).2f exceeds remaining "
                #             "advance of %(remaining).2f on bill '%(bill)s'."
                #         )
                #         % {
                #             "consume": consume,
                #             "remaining": src.advance_remaining,
                #             "bill": src.name,
                #         }
                #     )

        # ---------------------------------------------------------
        # 3. Standard Odoo posting
        # ---------------------------------------------------------
        res = super().action_post()

        # ---------------------------------------------------------
        # 4. Update advance bill consumed amount AFTER posting
        # ---------------------------------------------------------
        for move in self:
            if move.move_type not in _INVOICE_TYPES:
                continue

            for line in move._get_advance_deduction_lines():
                src = line.advance_bill_id
                consume = abs(line.price_subtotal)

                src.sudo().write({
                    "advance_consumed_amount":
                        src.advance_consumed_amount + consume
                })

        return res

    def button_draft(self):
        for move in self:
            if move.move_type not in _INVOICE_TYPES:
                continue
            for line in move._get_advance_deduction_lines():
                src = line.advance_bill_id
                consume = abs(line.price_subtotal)
                src.sudo().write({
                    "advance_consumed_amount": max(
                        0.0, src.advance_consumed_amount - consume
                    )
                })

        return super().button_draft()
        
        
    

    

    @api.onchange('partner_id')
    def _onchange_partner_id_beneficiary(self):
        super()._onchange_partner_id()
    
        for rec in self:
            partner = rec.partner_id
    
            if not partner:
                rec.beneficiary_type = False
                rec.partner_bank_id = False
                rec.tin = False
                rec.bank_account_number = False
                rec.bank_name = False
                rec.bank_code = False
                rec.branch_name = False
                rec.branch_code = False
                rec.account_type = False
                rec.branch_location = False
                continue
    
            bank = partner.bank_ids[:1]
    
            rec.beneficiary_type = partner.beneficiary_type_id.name or False
            rec.partner_bank_id = bank.id if bank else False
            rec.tin = partner.vat or False
    
            rec.bank_account_number = bank.acc_number if bank else False
            rec.bank_name = bank.bank_name if bank else False
            rec.bank_code = bank.bank_id.bic if bank and bank.bank_id else False
            rec.branch_code = bank.bank_id.branch_code if bank and bank.bank_id else False
            rec.account_type = bank.bank_id.account_type if bank and bank.bank_id else False
            rec.branch_name = bank.bank_id.city if bank and bank.bank_id else False
            rec.branch_location = bank.bank_id.city if bank and bank.bank_id else False
    @api.onchange('purchase_vendor_bill_id', 'purchase_id')
    def _onchange_purchase_auto_complete(self):

        res = super()._onchange_purchase_auto_complete()

        if self.purchase_id and self.purchase_id.payment_term_id:
            self.invoice_payment_term_id = (
                self.purchase_id.payment_term_id
            )

        return res
        
    # @api.constrains('advance_category_id')
    # def _check_advance_bill_limit(self):
    
    #     for move in self:
    
    #         category = move.advance_category_id
    
    #         if not category:
    #             continue
    
    #         max_count = category.advance_count
    
    #         if not max_count:
    #             continue
    
    #         existing_bills = self.search_count([
    #             ('id', '!=', move.id),
    #             ('partner_id', '=', move.partner_id.id),
    #             ('advance_category_id', '=', category.id),
    #             ('move_type', '=', 'in_invoice'),
    #             ('state', '!=', 'cancel'),
    #         ])
    
    #         if existing_bills >= max_count:
    #             raise ValidationError(_(
    #                 "Maximum %s advance bills allowed for category '%s'."
    #             ) % (
    #                 max_count,
    #                 category.name
    #             ))


    @api.constrains('advance_category_id', 'partner_id', 'segment1', 'bill_type_id','amount_total')
    def _check_advance_bill_limit(self):
        for move in self:
            # Apply only for Advance Bills
            if move.bill_type_id.bill_type != 'advance_bill':
                continue

            category = move.advance_category_id
            if not category:
                continue

            # ---------------------------------------------------------
            # Validate allowed ministry
            # ---------------------------------------------------------
            if (
                move.segment1
                and category.allowed_ministry_ids
                and move.segment1 not in category.allowed_ministry_ids
            ):
                raise ValidationError(_(
                    "Advance Category '%s' is not allowed for '%s'."
                ) % (
                    category.advance_type,
                    move.segment1.display_name,
                ))
            
            if move.amount_total > category.maximum_amount:
                raise ValidationError(_(
                    "The Bill Amount %.2f exceeds the maximum allowed amount %.2f "
                    "for advance category '%s'."
                ) % (
                    move.amount_total,
                    category.maximum_amount,
                    category.advance_type,
                ))

            # ---------------------------------------------------------
            # Validate maximum number of advance bills
            # ---------------------------------------------------------
            if category.advance_count:
                existing_bills = self.search_count([
                    ('id', '!=', move.id),
                    ('partner_id', '=', move.partner_id.id),
                    ('advance_category_id', '=', category.id),
                    ('bill_type_id.bill_type', '=', 'advance_bill'),
                    ('move_type', '=', 'in_invoice'),
                    ('state', 'not in', ['cancel', 'posted']),

                ])

                if existing_bills >= category.advance_count:
                    raise ValidationError(_(
                        "Maximum %s advance bill(s) are allowed for category '%s'."
                    ) % (
                        category.advance_count,
                        category.advance_type,
                    ))
            
            

                
                
                