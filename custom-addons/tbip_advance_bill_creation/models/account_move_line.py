from odoo import api, models,fields,_
from odoo.exceptions import ValidationError


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # Entered on Bill A (source advance bill) to define the advance amount.
    # Drives price_unit so that price_subtotal reflects the advance amount.
    advance_amount = fields.Monetary(
        string="Advance Amount",
        currency_field="currency_id",
        default=0.0,
        help="Enter the advance amount here. "
             "This sets the line price so that price_subtotal equals this value.",
    )

    # Set on Bill B (deduction bill) to link back to the source advance bill.
    advance_bill_id = fields.Many2one(
        "account.move",
        string="Advance Bill",
        copy=False,
        domain=[
            ("move_type", "in", ["out_invoice", "in_invoice"]),
            ("state", "=", "posted"),
            ("advance_total", ">", 0),
            ("advance_remaining", ">", 0),
        ],
        help="Source advance bill to deduct from. "
             "Auto-filled when the Advance Deduction Product is selected.",
    )
    is_advance = fields.Boolean(
        related="product_id.is_advance",
        store=True,
        readonly=True
    )
    advance_percentage = fields.Float(string="Advance %")
    recoupment_rate = fields.Float(
        string='Recoupment%'
    )
    
    budget_line_id = fields.Many2one(
        "budget.lines",
        string="Budget Line",
        compute="_compute_budget_line_id",
        store=True,
    )

    budget_balance = fields.Monetary(
        string="Budget Balance",
        currency_field="currency_id",
        compute="_compute_budget_line_id",
        store=True,
    )
    required_completion_certificate = fields.Boolean(
        string="Completion Certificate Required",
        store=True,
        readonly=True,
    )
    is_bill_tax_line = fields.Boolean(
        string="Bill Tax Line",
        copy=False,
        readonly=True,
        default=False,
    )
    entry_source = fields.Selection(
    [('cash_basis', 'Cash Basis'), ('payment', 'Payment')],
    string='Source', compute='_compute_entry_source')

    @api.depends('move_id.tax_cash_basis_origin_move_id')
    def _compute_entry_source(self):
        for line in self:
            move = line.move_id
            if move.tax_cash_basis_origin_move_id:
                line.entry_source = 'cash_basis'
            elif getattr(move, 'origin_payment_id', False) or getattr(move, 'payment_id', False):
                line.entry_source = 'payment'
            else:
                line.entry_source = False

    # @api.constrains("quantity", "purchase_line_id")
    # def _check_po_billing_quantity(self):
    #     for line in self.filtered(
    #         lambda l: l.purchase_line_id
    #         and l.move_id.contract_id.document_type == "po"
    #         and l.move_id.state == "draft"
    #     ):
    #         po_line = line.purchase_line_id
    #         others = self.env["account.move.line"].search([
    #             ("purchase_line_id", "=", po_line.id),
    #             ("move_id", "!=", line.move_id.id),
    #             ("move_id.state", "in", ["draft", "posted"]),
    #             ("move_id.move_type", "=", "in_invoice"),
    #         ])
    #         billed = sum(others.mapped("quantity"))
    #         if line.quantity + billed > po_line.product_qty:
    #             raise ValidationError(_(
    #                 "Quantity for %(product)s exceeds what is left on the Purchase Order "
    #                 "(ordered %(ordered)s, already on other bills %(billed)s).",
    #                 product=po_line.product_qty and po_line.product_id.display_name,
    #                 ordered=po_line.product_qty, billed=billed))            
    


    @api.depends(
        'real_account_id',
        'move_id.invoice_date',
        'move_id.company_id',
        'analytic_distribution',
    )
    def _compute_budget_line_id(self):
        BudgetLine = self.env['budget.lines']
        for line in self:
            line.budget_line_id = False
            line.budget_balance = 0.0
            move = line.move_id
            if not line.real_account_id or not move.invoice_date:
                continue
            account = line.real_account_id
            control_level = line.company_id.control_level
            domain = [
                ('date_from', '<=', move.invoice_date),
                ('date_to', '>=', move.invoice_date),
            ]
            candidates = BudgetLine.search(domain)
            # Get analytic ids from analytic_distribution
            analytic_distribution = line.analytic_distribution or {}
            analytic_ids = {
                int(a.strip())
                for key, percentage in analytic_distribution.items()
                if percentage
                for a in str(key).split(',')
                if a.strip()
            }
            budget_line = False
            total_balance = 0.0
            for candidate in candidates:
                # Control level match
                if control_level == 'group':
                    if not (
                        candidate.account_chapter_id
                        and candidate.account_chapter_id.id == account.chapter_group_id.id
                    ):
                        continue
                elif control_level == 'sub_group':
                    if not (
                        candidate.account_sub_chapter_id
                        and candidate.account_sub_chapter_id.id == account.account_chapter_id.id
                    ):
                        continue
                else:
                    if not (
                        candidate.account_id
                        and candidate.account_id.id == account.id
                    ):
                        continue
                # Budget line analytic segments
                budget_segment_ids = {
                    getattr(candidate, f"segment{i}").id
                    for i in range(1, 11)
                    if getattr(candidate, f"segment{i}", False)
                }
                if budget_segment_ids != analytic_ids:
                    continue
                if not budget_line:
                    budget_line = candidate
                total_balance += candidate.balance

            line.budget_line_id = budget_line
            if budget_line and budget_line.currency_id:
                line.budget_balance = budget_line.currency_id._convert(
                    total_balance,
                    move.currency_id,
                    move.company_id,
                    move.invoice_date,
                )
            else:
                line.budget_balance = total_balance

   
    @api.onchange("advance_amount")
    def _onchange_advance_amount(self):
        """When user enters advance_amount, push it into price_unit
        so that price_subtotal = advance_amount."""
        if self.advance_amount:
            self.price_unit = self.advance_amount

    @api.onchange("product_id","advance_percentage")
    def _onchange_advance_product(self):
        print("==============================advance")
        if self.move_id.milestone_id:
            print("==============================no advance % need advance")
            return
        advance_product = self.company_id.advance_product_id
        if not advance_product or not self.product_id:
            return
        if self.product_id.id != advance_product.id:
            return
        if not self.move_id.contract_id:
            return
        if self.move_id.contract_id:
            
            self.advance_percentage = (
                self.move_id.contract_id.advance_percentage or 0.0
            )
            self.advance_amount= self.move_id.contract_id.amount_total * self.move_id.contract_id.advance_percentage
           

            
       

        
        
    def _apply_advance_logic(self, move=None):

        move = move or self.move_id
    
        advance_product = move.company_id.advance_product_id
    
        if not advance_product or not self.product_id:
            return
    
        if self.product_id.id != advance_product.id:
            return
    
        # Only for NON milestone bills
        """if move.contract_id and not move.milestone_id:
            self.advance_percentage = (
                move.contract_id.advance_percentage or 0.0
            )
    
            self.advance_amount = (
                move.contract_id.amount_total
                * move.contract_id.advance_percentage
            )"""
    
        partner = move.partner_id
        if not partner:
            return
    
        domain = [
            ("partner_id", "=", partner.id),
            ("move_type", "in", ["out_invoice", "in_invoice"]),
            ("state", "=", "posted"),
            ("advance_total", ">", 0),
            ("advance_remaining", ">", 0),
            ("company_id", "=", (move.company_id or self.env.company).id),
            ("contract_id","=", move.contract_id.id),
            ("bill_type","=", "contract_advance_bill")
        ]
    
        # Segment matching
        for i in range(1, 11):
            seg_field = f"segment{i}"
            seg_val = getattr(move, seg_field, False)
    
            if seg_val:
                domain.append((seg_field, "=", seg_val.id))
            else:
                domain.append((seg_field, "=", False))
    
        src = self.env["account.move"].search(
            domain,
            limit=1,
            order="id desc"
        )
    
        print("===========================src", src, domain)
    
        if src:
            self.advance_bill_id = src.id
    
            # Milestone bill recoupment
            if move.milestone_id:
                # Remaining advance on the advance bill
                remaining_advance = src.advance_remaining or 0.0

                # Check if this is the last milestone
                milestones = move.contract_id.payment_milestone_ids.sorted(
                    key=lambda m: m.id
                )

                is_last = milestones and move.milestone_id.id == milestones[-1].id
                print("============================is_last",is_last,milestones[-1])
                recoupment_rate = (
                    move.milestone_id.purchase_id.recoupment_rate or 0.0
                )
                deduction_amount = (
                        move.milestone_id.amount * recoupment_rate
                    )
                if is_last:
                    deduction_amount = remaining_advance
                else:
                    deduction_amount = min(
                        deduction_amount,
                        remaining_advance
                    )
    
                self.recoupment_rate = recoupment_rate
                self.price_unit = -deduction_amount
                self.advance_amount = -deduction_amount
    
            # Normal advance adjustment
            else:
    
                self.price_unit = -src.advance_remaining
                self.advance_amount = -src.advance_remaining
    
            advance_product = move.company_id.advance_product_id

            if advance_product:
                expense_account = (
                    advance_product.property_account_expense_id
                    or advance_product.categ_id.property_account_expense_categ_id
                )

                if expense_account:
                    self.real_account_id = expense_account