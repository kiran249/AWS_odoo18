from odoo import models, api,fields,_
from odoo.exceptions import ValidationError
from odoo.fields import Date
from lxml import etree
import json
from odoo.exceptions import UserError

class AccountMove(models.Model):
    _inherit = 'account.move'

    

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        compute='_compute_employee_id',
        
        readonly=True,
    )

    retirement_date = fields.Date(
        string='Retirement Date',
        related='employee_id.retirement_date',
        
        readonly=True,
    )
    bill_count = fields.Integer(
        string='Previous Bills',
        compute='_compute_bill_count'
    )
    
    project_id = fields.Many2one("project.project",string="Project")
    project_code = fields.Char(related='project_id.project_code',readonly=True) 
    donor_reference = fields.Char(related='project_id.donor_reference',readonly=True)
    project_period_start = fields.Date(related='project_id.opening_date',readonly=True)
    project_period_end = fields.Date(related='project_id.closing_date',readonly=True)
    available_budget_balance = fields.Monetary(
        related='project_id.available_budget_balance',
        currency_field='currency_id',
        readonly=True,
    )
    fund_agency_type_id = fields.Many2one(
        related='project_id.funding_agency_id',
        string='Fund Agency',
        readonly=True,
    )
    total_allocation = fields.Monetary(
        related='project_id.cost_estimate_total',
        string='Total Allocation',
        currency_field='currency_id',
        readonly=True,
    )
    total_expended = fields.Monetary(
        string='Total Expended',
        compute='_compute_total_expended',
        currency_field='currency_id',
        store=True,
    )
    requisition_category_id = fields.Many2one(
        'requisition.category',
        string="Requisition Category"
    )
    beneficiary_type_id = fields.Many2one(
        related='partner_id.beneficiary_type_id',
        store=True,
        readonly=True,
    )
    contract_domain = fields.Char(
        string="Contract Domain",
        compute="_compute_contract_domain",
        store=False,
    )
    revenue_type = fields.Selection(
        [
            ("receive", "Receive"),
            ("refund", "Refund"),
        ],
        string="Revenue Type",
        copy=False,
    )
    revenue_line_ids = fields.One2many(
        "revenue.collection.line",
        "move_id",
        string="Revenue Lines",
    )
    project_domain = fields.Char(
        compute="_compute_project_domain",
        readonly=True,
    )

    bill_type_domain = fields.Char(
        compute="_compute_bill_type_domain",
        readonly=True,
    )
    claim_type = fields.Selection(
        [
            ('advance', 'Advance'),
        ],
        string="Claim Type",
        default=False,
    )

    government_guarantee_id = fields.Many2one(
        "government.guarantee",
        copy=False,
    )

    source_bill_id = fields.Many2one("account.move", string="Source Bill",copy=False, readonly=True, index=True)

    source_payment_id = fields.Many2one("account.payment", string="Source Payment",copy=False, readonly=True, index=True)

    recovery_guarantee_id = fields.Many2one("government.guarantee", string="Recovery for Guarantee",copy=False, readonly=True, index=True)

    _GUARANTEE_AUTO_POST = False   # True = post the recovery invoice automatically


    def _is_guarantee_bill(self):
        self.ensure_one()
        return bool(
            self.move_type == "in_invoice"
            and self.state == "posted"
            and self.government_guarantee_id
            and self.bill_type_id.bill_type == "contingent_liability_bill"
        )

    def _get_guarantee_paid_by_payment(self):
        """{payment_id: amount in bill currency} for bank-matched ('paid') outbound payments."""
        self.ensure_one()
        payable_lines = self.line_ids.filtered(
            lambda l: l.account_id.account_type == "liability_payable")
        result = {}
        for partial in payable_lines.matched_debit_ids:
            payment = partial.debit_move_id.move_id.origin_payment_id
            if (not payment
                    or payment.payment_type != "outbound"
                    or payment.state != "paid"):
                continue
            result[payment.id] = result.get(payment.id, 0.0) + partial.credit_amount_currency
        return result

    def _prepare_guarantee_recovery_line(self, payment, amount):
        self.ensure_one()
        bill_line = self.invoice_line_ids[:1]
        if not bill_line.product_id:
            raise UserError(_("Bill %s has no product on its line.", self.name))
        return {
            "product_id": bill_line.product_id.id,
            "name": _("Recovery of guarantee payment %s (%s)", self.name, payment.name),
            "quantity": 1,
            "price_unit": amount,
            "account_id": bill_line.account_id.id,
            "real_account_id": bill_line.real_account_id.id,
            "tax_ids": [(5, 0, 0)],
        }

    def _create_guarantee_recovery_invoices(self):
        Move = self.env["account.move"]
        created = Move
        for bill in self:
            if not bill._is_guarantee_bill():
                continue

            guarantee = bill.government_guarantee_id
            soe_partner = guarantee._get_soe_partner()
            if not soe_partner:
                raise UserError(_(
                    "Guarantee %s: the PSU/Government Agency has no linked partner.",
                    guarantee.name))
            

            currency = bill.currency_id
            all_invoiced = Move.search([
                ("source_bill_id", "=", bill.id),
                ("state", "!=", "cancel"),
            ])
            bill_remaining = bill.amount_total - sum(all_invoiced.mapped("amount_total"))

            for payment_id, paid in bill._get_guarantee_paid_by_payment().items():
                invoiced_for_payment = sum(
                    all_invoiced.filtered(
                        lambda m: m.source_payment_id.id == payment_id
                    ).mapped("amount_total"))
                to_invoice = currency.round(min(paid - invoiced_for_payment, bill_remaining))
                if currency.compare_amounts(to_invoice, 0.0) <= 0:
                    continue

                payment = self.env["account.payment"].browse(payment_id)
                segment_vals = {
                    f"segment{i}": bill[f"segment{i}"].id
                    for i in range(1, 11)
                    if f"segment{i}" in bill._fields and bill[f"segment{i}"]
                }

                invoice_vals = {
                    "move_type": "out_invoice",
                    "partner_id": soe_partner.id,
                    "invoice_date": payment.date or fields.Date.context_today(self),
                    "currency_id": currency.id,
                    "ref": _("%s / %s / %s", guarantee.name, bill.name, payment.name),
                    "recovery_guarantee_id": guarantee.id,
                    "source_bill_id": bill.id,
                    "source_payment_id": payment.id,
                    "invoice_line_ids": [
                        (0, 0, bill._prepare_guarantee_recovery_line(payment, to_invoice))],
                    **segment_vals,
                }
                invoice = Move.create(invoice_vals)
                if self._GUARANTEE_AUTO_POST:
                    invoice.action_post()
                bill_remaining -= to_invoice
                created |= invoice
        return created

    @api.constrains("amount_total", "government_guarantee_id", "bill_type_id", "state", "move_type")
    def _check_guarantee_bill_within_outstanding(self):
        for bill in self:
            if (bill.move_type != "in_invoice"
                    or bill.state == "cancel"
                    or not bill.government_guarantee_id
                    or bill.bill_type_id.bill_type != "contingent_liability_bill"):
                continue

            guarantee = bill.government_guarantee_id
            gcur = guarantee.currency_id

            # amount of this bill in the guarantee currency
            amount = bill.currency_id._convert(
                bill.amount_total, gcur, bill.company_id,
                bill.invoice_date or fields.Date.context_today(self))

            # other active bills of the same guarantee
            
            others = self.env["account.move"].sudo().search([
                ("government_guarantee_id", "=", guarantee.id),
                ("move_type", "=", "in_invoice"),
                ("bill_type_id.bill_type", "=", "contingent_liability_bill"),
                ("state", "!=", "cancel"),
                ("id", "!=", bill.id),
            ])
            already_billed = sum(
                o.currency_id._convert(
                    o.amount_total, gcur, o.company_id,
                    o.invoice_date or fields.Date.context_today(self))
                for o in others)
            available = guarantee.outstanding_amount
            if gcur.compare_amounts(amount, available) > 0:
                raise ValidationError(_(
                    "Bill amount (%(amount)s) cannot exceed the available outstanding "
                    "amount of guarantee %(guarantee)s (%(available)s).\n"
                    "Outstanding: %(outstanding)s, already billed in other bills: %(billed)s.",
                    amount=amount, guarantee=guarantee.name, available=max(available, 0.0),
                    outstanding=guarantee.outstanding_amount, billed=already_billed))

    @api.depends('beneficiary_type_id')
    def _compute_bill_type_domain(self):
        for move in self:
            domain = []

            if (
                move.beneficiary_type_id
                and move.beneficiary_type_id.beneficiary_type == 'contractor'
            ):
                domain = [
                    ('bill_type', 'not in', ['payroll_bill', 'pension_bill'])
                ]
            elif (
                move.beneficiary_type_id
                and move.beneficiary_type_id.beneficiary_type == 'pensioner'
            ):
                domain = [
                    ('bill_type', 'in', ['pension_bill'])
                ]

            move.bill_type_domain = json.dumps(domain)

    # @api.constrains('amount_total')
    # def _check_bill_amount(self):
    #     for move in self:
    #         if (
    #             move.move_type == 'in_invoice'
    #             and move.amount_total == 0
    #         ):
    #             raise ValidationError(
    #                 _("Bill amount must be greater than zero."))
    @api.onchange('beneficiary_type_id')
    def _onchange_beneficiary_type_id(self):
        if (
            self.beneficiary_type_id
            and self.beneficiary_type_id.beneficiary_type == 'contractor'
            and self.bill_type_id
            and self.bill_type_id.bill_type in ('payroll_bill', 'pension_bill')
        ):
            self.bill_type_id = False
        elif (
            self.beneficiary_type_id
            and self.beneficiary_type_id.beneficiary_type == 'pensioner'
            and self.bill_type_id
            and self.bill_type_id.bill_type not  in ('pension_bill')
        ):
            self.bill_type_id = False
    @api.depends('invoice_date', 'segment1')
    def _compute_project_domain(self):
        for rec in self:
            domain = [('id', '=', False)]

            if rec.invoice_date and rec.segment1:
                domain = [
                    ('fiscal_year_id.date_from', '<=', fields.Date.to_string(rec.invoice_date)),
                    ('fiscal_year_id.date_to', '>=', fields.Date.to_string(rec.invoice_date)),
                    ('department_id', '=', rec.segment1.id),
                    ('funding_agency_id.off_budget', '=', True),
                    ('state', '=', 'approved'),
                ]

            rec.project_domain = json.dumps(domain)
    @api.depends('state', 'amount_total')
    def _compute_total_expended(self):
        for rec in self:
            bills = self.env['account.move'].search([
                ('project_id', '=', rec.project_id.id),
                ('state', '=', 'posted'),
                ('move_type', '=', 'in_invoice'),
            ])

            rec.total_expended = sum(bills.mapped('amount_total'))
    @api.depends('contract_id')
    def _compute_bill_count(self):
        for rec in self:

            if not rec.contract_id:
                rec.bill_count = 0
                continue

            rec.bill_count = self.env['account.move'].search_count([
                ('contract_id', '=', rec.contract_id.id),
                ('id', '!=', rec.id),
                ('state', '=', 'posted'),
                ('project_id','=',self.project_id.id),
            ])

   
    # @api.depends('partner_id', 'segment1')
    # def _compute_contract_domain(self):
    #     for rec in self:
    #         base = []
    #         if rec.partner_id and not rec.segment1:
    #             base = [('partner_id', '=', rec.partner_id.id)]
    #         elif rec.segment1 and not rec.partner_id:
    #             base = [('segment1', '=', rec.segment1.id)]
    #         elif rec.partner_id and rec.segment1:
    #             base = [
    #                 ('partner_id', '=', rec.partner_id.id),
    #                 ('segment1', '=', rec.segment1.id),
    #             ]

    #         if base:
    #             domain = base + [('state', 'in', ['purchase'])]
    #         else:
    #             domain = []

    #         rec.contract_domain = str(domain)

    @api.depends('partner_id', 'segment1', 'bill_type_id')
    def _compute_contract_domain(self):
        for rec in self:
            base = []
            if rec.partner_id and not rec.segment1:
                base = [('partner_id', '=', rec.partner_id.id)]
            elif rec.segment1 and not rec.partner_id:
                base = [('segment1', '=', rec.segment1.id)]
            elif rec.partner_id and rec.segment1:
                base = [
                    ('partner_id', '=', rec.partner_id.id),
                    ('segment1', '=', rec.segment1.id),
                ]

            if rec.bill_type_id.bill_type == 'off_budget_bill':
                base += [('order_line.segment4.off_budget', '=', True)]

            if base:
                domain = base + [('state', 'in', ['purchase'])]
            else:
                domain = []
            rec.contract_domain = str(domain)

    @api.onchange('contract_id')
    def _onchange_contract_id(self):
        if self.contract_id and not self.partner_id:
            self.partner_id = self.contract_id.partner_id
        if self.contract_id and not self.segment1:
            self.segment1 = self.contract_id.segment1

    def _check_revenue_lines_required(self):
        for move in self:
            if move.revenue_type in ("receive", "refund") and not move.revenue_line_ids:
                raise UserError(
                    _("Please add at least one revenue line for Revenue Receive/Refund.")
                )
    # super from base
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        form_meta = res["views"].get("form")
        if not form_meta or not form_meta.get("arch"):
            return res

        arch = etree.fromstring(form_meta["arch"].encode("utf-8"))

        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        for node in arch.xpath(
            "//field[@name='revenue_line_ids']//field[starts-with(@name,'segment')]"
        ):
            field_name = node.get("name")

            plan = self.env["account.analytic.plan"].search(
                [("segments", "=", field_name)],
                limit=1,
            )

            try:
                modifiers = json.loads(node.get("modifiers") or "{}")
            except Exception:
                modifiers = {}

            # ----------------------------------------------------------
            # Remove the base module's invisible settings
            # ----------------------------------------------------------
            node.attrib.pop("invisible", None)
            modifiers.pop("invisible", None)

            # ----------------------------------------------------------
            # Hide unavailable segments as column_invisible
            # ----------------------------------------------------------
            if not plan or plan not in company_allowed_plans:
                node.set("column_invisible", "1")
                modifiers["column_invisible"] = True
                node.set("modifiers", json.dumps(modifiers))
                continue

            # ----------------------------------------------------------
            # Visible segment
            # ----------------------------------------------------------
            node.attrib.pop("column_invisible", None)
            modifiers.pop("column_invisible", None)

            # Dynamic Label
            node.set("string", plan.name or field_name.capitalize())

            # ----------------------------------------------------------
            # Skip Segment1 domain
            # It will use segment1_domain from revenue.collection.line
            # ----------------------------------------------------------
            # Segment1 of revenue lines uses the XML domain
            inside_revenue_line = bool(node.xpath("ancestor::field[@name='revenue_line_ids']"))

            if inside_revenue_line and field_name == "segment1":
                
                continue
                

            # ----------------------------------------------------------
            # Dynamic Domain for Segment2 - Segment10
            # ----------------------------------------------------------
            allowed_field = f"allowed_{field_name}_ids"
            allowed_values = getattr(
                user,
                allowed_field,
                self.env["account.analytic.account"],
            )

            if allowed_values:
                node.set(
                    "domain",
                    f"[('id','child_of',{allowed_values.ids}),('block_entries','=',False)]",
                )
            else:
                node.set(
                    "domain",
                    f"[('plan_id','=',{plan.id}),('block_entries','=',False)]",
                )

            node.set("modifiers", json.dumps(modifiers))

        form_meta["arch"] = etree.tostring(arch, encoding="unicode")
        
        return res
    def action_view_previous_bills(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Previous Bills',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('contract_id', '=', self.contract_id.id),
                ('id', '!=', self.id),
                ('state', '=', 'posted'),
                ('project_id','=',self.project_id.id)
            ],
            'context': {
                'create': False,
            },
        }
    

        
    @api.depends('move_type', 'bill_type_id')
    def _compute_partner_domain_html(self):
        super()._compute_partner_domain_html()

        today = fields.Date.today()

        for rec in self:

            if rec.move_type in ('in_invoice', 'in_refund'):
                rec.partner_domain = (
                    "[('state','=','approved'),"
                    "('sub_status_id.status_type','=','active'),"
                    "('is_lending_agencies','=',False),"
                    f"('valid_from','<=','{today}'),"
                    f"('valid_to','>=','{today}')]"
                )

            if (
                rec.move_type in ('in_invoice', 'in_refund')
                and rec.bill_type_id
                and rec.bill_type_id.bill_type == 'pension_bill'
            ):

                rec.partner_domain = (
                    "[('state','=','approved'),"
                    "('beneficiary_type_id.beneficiary_type','=','pensioner'),"
                    "('sub_status_id.status_type','=','active'),"
                    f"('valid_from','<=','{today}'),"
                    f"('valid_to','>=','{today}')]"
                )
    @api.constrains('partner_id', 'bill_type_id')
    def _check_single_pension_bill_per_vendor(self):
        for rec in self:
            if not rec.partner_id or not rec.bill_type_id:
                continue

            # adjust field/check based on your setup
            if rec.bill_type_id.bill_type != 'pension_bill':
                continue
            if rec.partner_id.is_company:
                continue
            existing_bill = self.search([
                ('id', '!=', rec.id),
                ('partner_id', '=', rec.partner_id.id),
                ('bill_type_id.bill_type', '=', 'pension_bill'),
                ('move_type', '=', 'in_invoice'),
                ('state', '=', 'posted'),
            ], limit=1)

            if existing_bill:
                raise ValidationError(_(
                    "A Pension Bill already exists for this vendor."
                ))
    @api.depends('partner_id')
    def _compute_employee_id(self):
        for rec in self:
            rec.employee_id = self.env['hr.employee'].search(
                [('work_contact_id', '=', rec.partner_id.id)],
                limit=1
            )
           

    # @api.constrains('invoice_date')
    # def _check_bill_date(self):
    #     for rec in self:
            
    #         if rec.invoice_date and rec.invoice_date > Date.today():
    #             raise ValidationError(
    #                 "Bill Date cannot be greater than today's date."
    #             )


    
    @api.constrains('amount_total', 'project_id','invoice_date',)
    def _check_bill_validations(self):

        for rec in self:

            # bill_amount = sum(
            #     rec.invoice_line_ids.filtered(
            #         lambda l:
            #             not l.display_type
            #             and l.price_subtotal > 0
            #     ).mapped('price_subtotal')
            # )

            # # Bill Amount > 0
            # if bill_amount <= 0:
            #     print("============================",bill_amount)
            #     raise ValidationError(
            #         "Bill amount must be greater than zero."
            #     )
            if ( rec.bill_type == 'off_budget_bill'):
                if not rec.project_id or not rec.invoice_date:
                    continue

                project = rec.project_id

                if (
                    project.opening_date
                    and rec.invoice_date < project.opening_date
                ):
                    raise ValidationError(
                        "Invoice Date cannot be before "
                        "Project Start Date."
                    )

                if (
                    project.closing_date
                    and rec.invoice_date > project.closing_date
                ):
                    raise ValidationError(
                        "Invoice Date cannot be after "
                        "Project End Date."
                    )
    # def action_post(self):

    #     for move in self.filtered(lambda m: m.revenue_type == "receive"):
    #         move._create_revenue_journal_items()

    #     for move in self.filtered(lambda m: m.revenue_type == "refund"):
    #         move._create_refund_journal_items()

    #     return super().action_post()

    def _create_revenue_journal_items(self):
        self.ensure_one()

        if not self.revenue_line_ids:
            raise UserError(_("Please add Revenue Lines."))

        if not self.journal_id.default_account_id:
            raise UserError(
                _("Please configure a Default Account on the selected Journal.")
            )

        # Remove draft journal items
        self.line_ids.unlink()

        vals_list = []
        total = 0.0

        for line in self.revenue_line_ids:

            total += line.amount

            vals_list.append((0, 0, {
                "name": line.label or "/",
                "account_id": line.account_id.id,
                
                "credit": line.amount,

            }))

        vals_list.append((0, 0, {
            "name": self.ref or _("Revenue Collection"),
            "account_id": self.journal_id.default_account_id.id,
            
            "debit": total,

        }))

        self.write({
            "line_ids": vals_list,
        })

    def _create_refund_journal_items(self):
        self.ensure_one()

        if not self.revenue_line_ids:
            raise UserError(_("Please add Revenue Lines."))

        if not self.journal_id.default_account_id:
            raise UserError(
                _("Please configure a Default Account on the selected Journal.")
            )

        # Remove existing draft journal items
        self.line_ids.unlink()

        vals_list = []
        total = 0.0

        for line in self.revenue_line_ids:
            total += line.amount

            # Debit Refund/Revenue Account
            vals_list.append((0, 0, {
                "name": line.label or "/",
                "account_id": line.account_id.id,
                
                "debit": line.amount,
            }))

        # Credit Bank
        vals_list.append((0, 0, {
            "name": self.ref or _("Revenue Refund"),
            "account_id": self.journal_id.default_account_id.id,
            
            "credit": total,
        }))

        self.write({
            "line_ids": vals_list,
        })

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)

        for move in moves:
            if move.move_type == "entry":
                if move.revenue_type == "receive":
                    move._create_revenue_journal_items()
                elif move.revenue_type == "refund":
                    move._create_refund_journal_items()

        return moves
    @api.constrains('contract_id', 'bill_type')
    def _check_single_advance_bill(self):

        for rec in self:

            if (
                rec.bill_type != 'contract_advance_bill'
                or not rec.contract_id
            ):
                continue

            advance_bill = self.env['account.move'].search([
                ('id', '!=', rec.id),
                ('contract_id', '=', rec.contract_id.id),
                ('bill_type', '=', 'contract_advance_bill'),
                ('state', '=', 'posted'),
            ], limit=1)

            if advance_bill:
                raise ValidationError(
                    "An Advance Bill already exists "
                    "for this Contract."
                )
                
    @api.onchange("bill_type_id")
    def _onchange_bill_type_id(self):
        segment_fields = [f"segment{i}" for i in range(1, 11)]

        for rec in self:
            if not rec.bill_type_id:
                # Disabled: this wiped the segments the user had selected.
                # for field in segment_fields:
                #     rec[field] = False
                continue

            for field in segment_fields:
                # Take the segment from the bill type only if set there,
                # otherwise keep the user's selection.
                bill_type_segment = rec.bill_type_id[field]
                if bill_type_segment:
                    rec[field] = bill_type_segment
    
    def _check_budget_for_in_invoice_move(self):
        excluded_moves = self.filtered(
            lambda m: (
                m.bill_type_id
                and (
                    m.bill_type_id.bill_type == "off_budget_bill"
                    or (
                        m.bill_type_id.bill_type == "disaster_bill"
                        and m.state != "approved"
                    )
                )
            )
        )

        normal_moves = self - excluded_moves

        if excluded_moves:
            excluded_moves.write({
                "show_confirm_button": True,
                "matched_budget": True,
            })

        if normal_moves:
            return super(AccountMove, normal_moves)._check_budget_for_in_invoice_move()

        return True
    def _compute_payments_widget_to_reconcile_info(self):
        for move in self:
            move.invoice_outstanding_credits_debits_widget = False
            move.invoice_has_outstanding = False

            # Removed the standard condition:
            # if move.state != 'posted' \
            #         or move.payment_state not in ('not_paid', 'partial') \
            #         or not move.is_invoice(include_receipts=True):
            #     continue

            pay_term_lines = move.line_ids.filtered(
                lambda line: line.account_id.account_type in (
                    'asset_receivable',
                    'liability_payable',
                )
            )

            domain = [
                ('account_id', 'in', pay_term_lines.account_id.ids),
                ('parent_state', '=', 'posted'),
                *move._check_company_domain(move.company_id),
                ('partner_id', '=', move.commercial_partner_id.id),
                ('reconciled', '=', False),
                '|',
                ('amount_residual', '!=', 0.0),
                ('amount_residual_currency', '!=', 0.0),
            ]
            # Only payments of the bill's own organisation (or with none).
            if move.segment1:
                domain += [
                    '|',
                    ('move_id.segment1', '=', False),
                    ('move_id.segment1', 'child_of', move.segment1.id),
                ]

            payments_widget_vals = {
                'outstanding': True,
                'content': [],
                'move_id': move.id,
            }

            if move.is_inbound():
                domain.append(('balance', '<', 0.0))
                payments_widget_vals['title'] = _('Outstanding credits')
            else:
                domain.append(('balance', '>', 0.0))
                payments_widget_vals['title'] = _('Outstanding debits')

            lines = self.env['account.move.line'].search(domain)
            # Skip entries the user is not allowed to read (avoids Access Error).
            readable_moves = lines.move_id._filtered_access('read')
            for line in lines.filtered(lambda l: l.move_id in readable_moves):
                if line.currency_id == move.currency_id:
                    amount = abs(line.amount_residual_currency)
                else:
                    amount = line.company_currency_id._convert(
                        abs(line.amount_residual),
                        move.currency_id,
                        move.company_id,
                        line.date,
                    )

                if move.currency_id.is_zero(amount):
                    continue

                payments_widget_vals['content'].append({
                    'journal_name': line.ref or line.move_id.name,
                    'amount': amount,
                    'currency_id': move.currency_id.id,
                    'id': line.id,
                    'move_id': line.move_id.id,
                    'date': fields.Date.to_string(line.date),
                    'account_payment_id': line.payment_id.id,
                })

            if payments_widget_vals['content']:
                move.invoice_outstanding_credits_debits_widget = payments_widget_vals
                move.invoice_has_outstanding = True

    def action_check_monthly_cash_plan(self):
        """Skip Monthly Cash Plan validation for Off Budget and Disaster bills."""
        moves = self.filtered(
            lambda m: m.bill_type not in ("off_budget_bill", "disaster_bill")
        )
        if not moves:
            return True

        return super(AccountMove, moves).action_check_monthly_cash_plan()


    def _check_cash_limit_releae_plan(self):
        """Skip Cash Limit Release Plan validation for Off Budget and Disaster bills."""
        moves = self.filtered(
            lambda m: m.bill_type not in ("off_budget_bill", "disaster_bill")
        )
        if not moves:
            return True

        return super(AccountMove, moves)._check_cash_limit_releae_plan()

    @api.constrains('segment1', 'bill_type_id')
    def _check_technical_revenue_mapping(self):
        for move in self:
            if not move.segment1 or not move.bill_type_id:
                continue

            # Replace with your actual condition
            if move.bill_type_id.bill_type != 'technical_revenue_bill':
                continue

            mapping = self.env['organization.account.mapping'].search([
                ('segment1', '=', move.segment1.id)
            ], limit=1)

            if not mapping or not mapping.account_ids:
                raise ValidationError(_(
                    "No Technical Revenue Account is mapped for the selected Organization '%s'. "
                    "Please configure it in Technical Revenue Mapping."
                ) % move.segment1.display_name)

    @api.constrains("amount_total","segment1","bill_type",)
    def _check_available_revenue(self):

        Mapping = self.env["organization.account.mapping"]

        for move in self:

            if move.bill_type != "technical_revenue_bill":
                continue

            mapping = Mapping.search([
                ("segment1", "=", move.segment1.id)
            ], limit=1)

            if not mapping:
                continue

            if move.amount_total > mapping.available_revenue:

                raise ValidationError(_(
                    "Bill Amount exceeds Available Technical Revenue.\n\n"
                    "Available : %.2f\n"
                    "Bill : %.2f"
                ) % (
                    mapping.available_revenue,
                    move.amount_total
                ))
    @api.onchange('bill_type', 'contract_id')
    def _onchange_retention_bill(self):

        if self.bill_type != 'retention_bill':
            return

        if not self.contract_id:
            return

        # -------------------------------------------------------
        # Get all milestones of the selected contract
        # -------------------------------------------------------
        milestones = self.env['purchase.payment.milestone'].search([
            ('purchase_id', '=', self.contract_id.id)
        ])

        if not milestones:
            raise ValidationError(
                _("No milestones found for the selected contract.")
            )

        # -------------------------------------------------------
        # Validate all milestones are Paid
        # -------------------------------------------------------
        unpaid_milestones = milestones.filtered(
            lambda m: m.state != 'paid'
        )

        # if unpaid_milestones:
        #     raise ValidationError(_(
        #         "Retention Bill can only be created after all milestones "
        #         "of the contract are in the Paid state."
        #     ))

        # -------------------------------------------------------
        # Find Retention Product
        # -------------------------------------------------------
        retention_product = self.env['product.template'].search([
            ('is_retention', '=', True)
        ], limit=1)

        if not retention_product:
            raise ValidationError(
                _("Please configure a Retention Product.")
            )

        # -------------------------------------------------------
        # Calculate Total Retention
        # -------------------------------------------------------
        total_retention = sum(
            milestones.mapped('retention_amount')
        )

        # -------------------------------------------------------
        # Load Retention Line
        # -------------------------------------------------------
        retention_line = self.env['account.move.line'].new({
            'move_id': self._origin.id or False,
            'product_id': retention_product.id,
            'quantity': 1,
            'price_unit': total_retention,
            'name': retention_product.display_name,
        })

        self.invoice_line_ids |= retention_line


    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        if (
            self.env.context.get("default_revenue_type") in ("receive", "refund")
            and "journal_id" in fields_list
        ):
            company = self.env.company

            segment1_id = res.get("segment1") or self.env.context.get("default_segment1")

            bank_journal = False

            # ---------------------------------------------------------
            # Search by Segment and Parent Segments
            # ---------------------------------------------------------
            segment = self.env["account.analytic.account"].browse(segment1_id) if segment1_id else False

            while segment and not bank_journal:
                bank_journal = self.env["account.journal"].search([
                    ("type", "=", "bank"),
                    ("payment_type", "=", "payment"),
                    ("company_id", "=", company.id),
                    ("allow_journal_entries", "=", True),
                    ("segment1", "=", segment.id),
                ], limit=1)

                segment = segment.parent_id

            # ---------------------------------------------------------
            # Fallback to Treasury Journal
            # ---------------------------------------------------------
            if not bank_journal:
                bank_journal = self.env["account.journal"].search([
                    ("type", "=", "bank"),
                    ("payment_type", "=", "payment"),
                    ("company_id", "=", company.id),
                    ("allow_journal_entries", "=", True),
                    ("is_treasury", "=", True),
                ], limit=1)

            if bank_journal:
                res["journal_id"] = bank_journal.id

        return res
    @api.depends("company_id", "invoice_filter_type_domain", "revenue_type", "segment1")
    def _compute_suitable_journal_ids(self):
        for record in self:

            # ---------------------------------------------------------
            # Revenue Collection / Refund Journal Entry
            # ---------------------------------------------------------
            if (
                record.move_type == "entry"
                and record.revenue_type in ("receive", "refund")
            ):
                domain = [
                    ("type", "=", "bank"),
                    
                    ("allow_journal_entries", "=", True),
                    "|",
                    ("company_id", "=", record.company_id.id),
                    ("company_id", "=", record.company_id.parent_id.id),
                ]

                journals = self.env["account.journal"]

                # Search using segment hierarchy
                segment = record.segment1
                while segment and not journals:
                    journals = self.env["account.journal"].search(
                        domain + [("segment1", "=", segment.id)]
                    )
                    segment = segment.parent_id

                # Treasury fallback
                if not journals:
                    journals = self.env["account.journal"].search(
                        domain + [("is_treasury", "=", True)]
                    )

                record.suitable_journal_ids = [(6, 0, journals.ids)]

            # ---------------------------------------------------------
            # Existing Receipt / Payment / Contra logic
            # ---------------------------------------------------------
            elif (
                (
                    self.env.context.get("receipt_voucher")
                    or self.env.context.get("payment_voucher")
                    or self.env.context.get("contra_voucher")
                )
                and record.move_type == "entry"
            ):
                domain = [
                    "|",
                    ("company_id", "=", record.company_id.id),
                    ("company_id", "=", record.company_id.parent_id.id),
                    ("allow_journal_entries", "=", True),
                ]

                if self.env.context.get("receipt_voucher"):
                    domain.append(("payment_type", "=", "receipt"))
                elif self.env.context.get("payment_voucher"):
                    domain.append(("payment_type", "=", "payment"))
                elif self.env.context.get("contra_voucher"):
                    domain.append(("payment_type", "=", "contra"))

                journals = self.env["account.journal"].search(domain)
                record.suitable_journal_ids = [(6, 0, journals.ids)]

            else:
                super(AccountMove, record)._compute_suitable_journal_ids()

    def _create_bill_encumbrance_analytic_line(self):
        """Create a negative analytic line to consume the PO encumbrance."""
        AnalyticLine = self.env['account.analytic.line']
        IrConfig = self.env['ir.config_parameter'].sudo()

        enable_budget_control = IrConfig.get_param(
            'tbip_base.enable_budget_control'
        ) in ['1', True, 'True', 'true', 'TRUE']

        if not enable_budget_control:
            return

        for move in self.filtered(lambda m: m.move_type == 'in_invoice'):

            analytic_vals = []

            for bill_line in move.invoice_line_ids.filtered(lambda l: l.purchase_line_id):

                encumbrance_line = AnalyticLine.search([
                    ('purchase_line_id', '=', bill_line.purchase_line_id.id),
                    ('is_encumbrance', '=', True),
                ], limit=1)

                if not encumbrance_line:
                    continue

                vals = {
                    'name': f"[{move.name}] Bill Commitment",
                    'amount': -abs(bill_line.price_subtotal),
                    'unit_amount': bill_line.quantity,
                    'ref': move.name,
                    'partner_id': move.partner_id.id,
                    'general_account_id': encumbrance_line.general_account_id.id,
                    'product_id': encumbrance_line.product_id.id,
                    'date': move.invoice_date or move.date,
                    'category': encumbrance_line.category,
                    'company_id': move.company_id.id,
                    'purchase_line_id': bill_line.purchase_line_id.id,
                    'is_encumbrance': True,
                    'move_line_id': bill_line.id,
                }

                # Copy all analytic dimensions
                for plan in self.env['account.analytic.plan'].search([]):
                    column = plan._column_name()
                    if hasattr(encumbrance_line, column):
                        vals[column] = getattr(encumbrance_line, column).id or False

                analytic_vals.append(vals)

            if analytic_vals:
                AnalyticLine.create(analytic_vals)
    def _reverse_bill_encumbrance(self):
        """Reverse Bill Encumbrance when Vendor Bill is reset to Draft or Cancelled."""
        AnalyticLine = self.env['account.analytic.line']
        IrConfig = self.env['ir.config_parameter'].sudo()

        enable_budget_control = IrConfig.get_param(
            'tbip_base.enable_budget_control'
        ) in ['1', True, 'True', 'true', 'TRUE']

        if not enable_budget_control:
            return

        for move in self.filtered(lambda m: m.move_type == 'in_invoice'):

            bill_encumbrance_lines = AnalyticLine.search([
                ('move_line_id', 'in', move.invoice_line_ids.ids),
                ('is_encumbrance', '=', True),
                ('amount', '<', 0),
            ])

            if not bill_encumbrance_lines:
                continue

            reversal_vals = []

            for line in bill_encumbrance_lines:
                vals = {
                    'name': f"[{move.name}] Bill Commitment Reversal",
                    'amount': -line.amount,
                    'unit_amount': line.unit_amount,
                    'ref': move.name,
                    'partner_id': line.partner_id.id,
                    'general_account_id': line.general_account_id.id,
                    'product_id': line.product_id.id,
                    'date': fields.Date.context_today(self),
                    'category': line.category,
                    'company_id': line.company_id.id,
                    'purchase_line_id': line.purchase_line_id.id,
                    'move_line_id': line.move_line_id.id,
                    'is_encumbrance': True,
                }

                # Copy all analytic dimensions
                for plan in self.env['account.analytic.plan'].search([]):
                    column = plan._column_name()
                    if hasattr(line, column):
                        vals[column] = getattr(line, column).id or False

                reversal_vals.append(vals)

            if reversal_vals:
                AnalyticLine.create(reversal_vals)
    

    

    def _check_off_budget_contract_balance(self):
        for move in self.filtered(
            lambda m: m.move_type == "in_invoice"
            and m.bill_type == "off_budget_bill"
            and m.contract_id
            and m.project_id
        ):
            expended = self.env["account.move"].search([
                ("id", "!=", move.id),
                ("state", "=", "posted"),
                ("move_type", "=", "in_invoice"),
                ("bill_type", "=", "off_budget_bill"),
                ("contract_id", "=", move.contract_id.id),
                ("project_id", "=", move.project_id.id),
            ]).mapped("amount_total")

            total_expended = sum(expended)
            remaining_balance = move.total_allocation - total_expended

            if move.amount_total > remaining_balance:
                raise ValidationError(_(
                    "Bill amount (%(bill)s) exceeds the remaining contract balance "
                    "(%(remaining)s) for project '%(project)s'."
                ) % {
                    "bill": move.amount_total,
                    "remaining": remaining_balance,
                    "project": move.project_id.display_name,
                })

    def _create_commitment_bill_reversal_analytic_line(self):
        """Create a negative analytic line to consume the Commitment Plan
        (other.commitment) encumbrance for a payroll or disaster
        bill - salary/allowance and other-expenditure use the same
        mechanism, distinguished by commitment_type on the source plan.

        There is no direct FK from a bill line to the
        other.commitment.line that generated the encumbrance, so the
        match is reconstructed from (fiscal year, full segment1-10 key,
        account) - the same key fetch_from_budget used when the plan lines
        were created.

        Multiple other.commitment.line records can legitimately
        match that key across revisions (one per revision of the same
        plan) - that is expected, not an error. Disambiguation happens one
        level down: for a given FY-relative month, only one of those
        plan_lines should ever have a still-positive, unconsumed
        encumbrance at a time - never both, by construction of the
        revision delete/regenerate logic. If more than one positive
        encumbrance is found for the same month, that invariant has been
        violated upstream and we skip rather than guess.
        """
        AnalyticLine = self.env['account.analytic.line']
        OtherCommitmentLine = self.env['other.commitment.line']
        FiscalYear = self.env['account.fiscal.year']

        IrConfig = self.env['ir.config_parameter'].sudo()
        enable_budget_control = IrConfig.get_param(
            'tbip_base.enable_budget_control'
        ) in ['1', True, 'True', 'true', 'TRUE']

        if not enable_budget_control:
            return

        analytic_plans = self.env['account.analytic.plan'].search([])

        # payroll_bill -> commitment_type 'salary', disaster_bill -> 'other'
        bill_type_to_commitment_type = {
            'payroll_bill': 'salary',
            'disaster_bill': 'other',
        }

        target_moves = self.filtered(
            lambda m: m.move_type == 'in_invoice'
            and m.bill_type in bill_type_to_commitment_type
        )

        for move in target_moves:

            commitment_type = bill_type_to_commitment_type[move.bill_type]

            if not move.invoice_date or not move.segment1:
                continue

            fy = FiscalYear.search([
                ('date_from', '<=', move.invoice_date),
                ('date_to', '>=', move.invoice_date),
                ('company_id', '=', move.company_id.id),
            ], limit=1)

            if not fy:
                continue

            fy_idx = (
                (move.invoice_date.year - fy.date_from.year) * 12
                + (move.invoice_date.month - fy.date_from.month)
                + 1
            )

            move_segment_domain = []
            for i in range(1, 11):
                seg = getattr(move, f'segment{i}', False)
                move_segment_domain.append((f'segment{i}', '=', seg.id if seg else False))

            analytic_vals = []

            candidate_lines = move.invoice_line_ids.filtered(
                lambda l: l.real_account_id
                and l.real_account_id.account_type not in ('asset_cash', 'liability_payable')
                and not l.tax_line_id
            )

            for bill_line in candidate_lines:
                account = bill_line.real_account_id

                # Salary bills only ever consume salary-flagged accounts;
                # disaster/other-expenditure bills rely entirely on the
                # plan_lines search below (account_id match) since there's
                # no single boolean on the account for "other expenditure".
                if commitment_type == 'salary' and not account._is_salary_allowance_account():
                    continue

                plan_lines = OtherCommitmentLine.search([
                    ('plan_id.fiscal_year_id', '=', fy.id),
                    ('plan_id.company_id', '=', move.company_id.id),
                    ('plan_id.state', '=', 'approved'),
                    ('plan_id.commitment_type', '=', commitment_type),
                    ('account_id', '=', account.id),
                ] + move_segment_domain)

                if not plan_lines:
                    continue

                encumbrance_lines = AnalyticLine.search([
                    ('salary_encumbrance_source_line_id', 'in', plan_lines.ids),
                    ('salary_encumbrance_fy_index', '=', fy_idx),
                    ('is_encumbrance', '=', True),
                    ('amount', '>', 0),
                ])

                if len(encumbrance_lines) > 1:
                    continue
                if not encumbrance_lines:
                    continue

                encumbrance_line = encumbrance_lines

                already_consumed = AnalyticLine.search_count([
                    ('move_line_id', '=', bill_line.id),
                    ('is_encumbrance', '=', True),
                    ('amount', '<', 0),
                ])

                if already_consumed:
                    continue

                vals = {
                    'name': f"[{move.name}] {'Salary' if commitment_type == 'salary' else 'Other Expenditure'} Bill Commitment Reversal",
                    'amount': -abs(bill_line.price_subtotal),
                    'unit_amount': bill_line.quantity,
                    'ref': move.name,
                    'partner_id': move.partner_id.id,
                    'general_account_id': encumbrance_line.general_account_id.id,
                    'product_id': encumbrance_line.product_id.id,
                    'date': move.invoice_date or move.date,
                    'category': encumbrance_line.category,
                    'company_id': move.company_id.id,
                    'move_line_id': bill_line.id,
                    'is_encumbrance': True,
                }
                for plan in analytic_plans:
                    column = plan._column_name()
                    if hasattr(encumbrance_line, column):
                        vals[column] = getattr(encumbrance_line, column).id or False

                analytic_vals.append(vals)

            if analytic_vals:
                AnalyticLine.create(analytic_vals)

    def _reverse_commitment_bill_reversal(self):
        """Reverse a Salary/Allowance or Other Expenditure Bill Commitment
        Reversal when the bill (payroll_bill or disaster_bill) is reset to
        Draft or Cancelled. Matched purely on move_line_id + is_encumbrance
        + negative amount + salary_encumbrance_source_line_id presence -
        that presence is what distinguishes these lines from PO/debt
        reversal lines on the same move, which never carry that field."""
        AnalyticLine = self.env['account.analytic.line']
        IrConfig = self.env['ir.config_parameter'].sudo()

        enable_budget_control = IrConfig.get_param(
            'tbip_base.enable_budget_control'
        ) in ['1', True, 'True', 'true', 'TRUE']

        if not enable_budget_control:
            return

        analytic_plans = self.env['account.analytic.plan'].search([])

        target_moves = self.filtered(
            lambda m: m.move_type == 'in_invoice'
            and m.bill_type in ('payroll_bill', 'disaster_bill')
        )

        for move in target_moves:

            commitment_lines = AnalyticLine.search([
                ('move_line_id', 'in', move.invoice_line_ids.ids),
                ('is_encumbrance', '=', True),
                ('salary_encumbrance_source_line_id', '!=', False),
                ('amount', '<', 0),
            ])

            if not commitment_lines:
                continue

            reversal_vals = []

            for line in commitment_lines:
                vals = {
                    'name': f"[{move.name}] Bill Commitment Reversal (Undo)",
                    'amount': -line.amount,
                    'unit_amount': line.unit_amount,
                    'ref': move.name,
                    'partner_id': line.partner_id.id,
                    'general_account_id': line.general_account_id.id,
                    'product_id': line.product_id.id,
                    'date': fields.Date.context_today(self),
                    'category': line.category,
                    'company_id': line.company_id.id,
                    'move_line_id': line.move_line_id.id,
                    'is_encumbrance': True,
                }

                for plan in analytic_plans:
                    column = plan._column_name()
                    if hasattr(line, column):
                        vals[column] = getattr(line, column).id or False

                reversal_vals.append(vals)

            if reversal_vals:
                AnalyticLine.create(reversal_vals)

    def write(self, vals):
        res = super().write(vals)

        # Prevent recursion when updating line_ids
        if not self.env.context.get("skip_revenue_sync"):
            trigger_fields = {
                "revenue_line_ids",
                "journal_id",
                "revenue_type",
                "ref",
            }

            if trigger_fields.intersection(vals):
                for move in self.filtered(
                    lambda m: m.move_type == "entry"
                    and m.state == "draft"
                    and m.revenue_type in ("receive", "refund")
                ):
                    if move.revenue_type == "receive":
                        move.with_context(skip_revenue_sync=True)._create_revenue_journal_items()
                    else:
                        move.with_context(skip_revenue_sync=True)._create_refund_journal_items()

        if vals.get('state') == 'posted':
            vendor_bills = self.filtered(
                lambda m: m.move_type == 'in_invoice'
            )

            vendor_bills.filtered(
                lambda m: m.bill_type in ('payroll_bill', 'disaster_bill')
            )._create_commitment_bill_reversal_analytic_line()

            vendor_bills.filtered(
                lambda m: m.bill_type not in ('payroll_bill', 'disaster_bill')
            )._create_bill_encumbrance_analytic_line()

        elif vals.get('state') in ('draft', 'cancel'):
            vendor_bills = self.filtered(
                lambda m: m.move_type == 'in_invoice'
            )

            vendor_bills.filtered(
                lambda m: m.bill_type in ('payroll_bill', 'disaster_bill')
            )._reverse_commitment_bill_reversal()

            vendor_bills.filtered(
                lambda m: m.bill_type not in ('payroll_bill', 'disaster_bill')
            )._reverse_bill_encumbrance()

        return res

    # @api.onchange("exchange_rate")
    # def _onchange_cash_plan_exchange_rate(self):
    #     print("=========================================ex1")
    #     for move in self:
    #         print("=========================================ex2")
    #         for line in move.invoice_line_ids:
    #             print("=========================================ex3")
    #             if not line.cash_plan_line_id:
    #                 print("=========================================ex4")
    #                 line.cash_plan_amount = 0.0
    #                 continue

    #             original_amount = line.cash_plan_line_id.remaining_amount

    #             if move.currency_id != move.company_id.currency_id:
    #                 line.cash_plan_amount = (
    #                     original_amount / (move.exchange_rate or 1.0)
    #                 )
    #             else:
    #                 line.cash_plan_amount = original_amount
class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    technical_revenue_amount = fields.Monetary(
        compute="_compute_technical_revenue_amount",
        currency_field="currency_id",
    )

    technical_revenue_remaining = fields.Monetary(
        string="Technical Revenue Balance",
        compute="_compute_technical_revenue_remaining",
        currency_field="currency_id",
    )

    cash_plan_amount = fields.Monetary(
        string="Cash Plan Amount",
        currency_field="currency_id",
        compute="_compute_cash_plan_amount",
        store=True,
        readonly=True,
    )
    product_domain = fields.Char(
        compute="_compute_product_domain",
    )
  
    @api.depends("move_id.bill_type_id")
    def _compute_product_domain(self):
        for line in self:
            domain = []

            if (
                line.move_id.bill_type_id
                and line.move_id.bill_type_id.bill_type == "pension_bill"
            ):
                domain = [("is_pension", "=", True)]

            line.product_domain = json.dumps(domain)

    @api.depends(
    "move_id.bill_type_id",
    "move_id.invoice_line_ids.price_subtotal",
    "move_id.invoice_line_ids.analytic_distribution",
    "analytic_distribution",
    )
    def _compute_technical_revenue_remaining(self):
        Mapping = self.env["organization.account.mapping"]

        for line in self:
            line.technical_revenue_remaining = 0.0

            move = line.move_id
            if not move:
                continue

            if move.bill_type_id.bill_type != "technical_revenue_bill":
                continue
            current_distribution = line.analytic_distribution or {}
            if not current_distribution:
                continue
            # ---------------------------------------------------------
            # Find the Technical Revenue Mapping dynamically
            # using the segment values of the move.
            # ---------------------------------------------------------
            segment_fields = [
                field_name
                for field_name in Mapping._fields
                if field_name.startswith("segment")
                and field_name[7:].isdigit()
            ]

            mapping_domain = []

            for field_name in segment_fields:
                value = getattr(move, field_name, False)

                if value:
                    mapping_domain.append(
                        (field_name, "=", value.id)
                    )

            if not mapping_domain:
                continue

            mapping = Mapping.search(
                mapping_domain,
                limit=1,
            )

            if not mapping:
                continue

            # Calculate amount already used by previous/current lines
            # having the same analytic distribution.
            utilized_amount = 0.0

            for bill_line in move.invoice_line_ids:

                bill_distribution = (
                    bill_line.analytic_distribution or {}
                )

                if not bill_distribution:
                    continue

                # Only lines with the same analytic combination
                # should contribute to the current balance.
                if bill_distribution != current_distribution:
                    continue

                utilized_amount += bill_line.price_subtotal

                # Stop at the current line.
                if bill_line == line:
                    break

            # ---------------------------------------------------------
            # Calculate remaining technical revenue
            # ---------------------------------------------------------
            line.technical_revenue_remaining = (
                mapping.allowed_revenue - utilized_amount
            )        

  
    @api.depends(
        'move_id.segment1',
        'move_id.bill_type_id',
    )
    def _compute_technical_revenue_amount(self):
        Mapping = self.env['organization.account.mapping']

        for line in self:
            line.technical_revenue_amount = 0.0

            move = line.move_id

            if not move.segment1:
                continue

            if move.bill_type_id.bill_type != 'technical_revenue_bill':
                continue

            mapping = Mapping.search([
                ('segment1', '=', move.segment1.id)
            ], limit=1)

            if mapping:
                line.technical_revenue_amount = mapping.allowed_revenue

    @api.depends(
        "move_id.invoice_date",
        "move_id.segment1",
        "real_account_id",
    )
    def _compute_cash_plan_amount(self):
        CashPlan = self.env["monthly.cash.plan"]

        for line in self:
            line.cash_plan_amount = 0.0

            move = line.move_id

            if (
                not move.invoice_date
                or not move.segment1
                or not line.real_account_id
                or move.move_type != "in_invoice"
            ):
                continue

            month = str(move.invoice_date.month)

            cash_plan = CashPlan.search([
                ("plan_type", "=", "expenditure"),
                ("state", "=", "approved"),
                ("month_selection", "=", month),
                ("fiscal_year_id.date_from", "<=", move.invoice_date),
                ("fiscal_year_id.date_to", ">=", move.invoice_date),
                ("line_ids.segment1", "=", move.segment1.id),
                ("line_ids.account_id", "=", line.real_account_id.id),
            ], limit=1)

            if not cash_plan:
                continue

            cash_plan_line = cash_plan.line_ids.filtered(
                lambda l: l.segment1 == move.segment1
                and l.account_id == line.real_account_id
            )[:1]

            if cash_plan_line:
                line.cash_plan_amount = cash_plan_line.remaining_amount