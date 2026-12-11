from odoo import api, fields, models, _
from odoo.exceptions import UserError
import io
import base64

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.styles import Protection
from lxml import etree
import json
from odoo.tools.safe_eval import safe_eval
from odoo.exceptions import ValidationError

class PayrollImport(models.Model):
    _name = "payroll.import"
    _description = "Payroll Import"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="Reference",
        readonly=True,
        default=lambda self: _("New"),
        copy=False,
        tracking=True,
    )

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "In Progress"),
            ("approved", "Approved"),
        ],
        default="draft",
        tracking=True,
    )

    month = fields.Selection(
        [
            ("1", "January"),
            ("2", "February"),
            ("3", "March"),
            ("4", "April"),
            ("5", "May"),
            ("6", "June"),
            ("7", "July"),
            ("8", "August"),
            ("9", "September"),
            ("10", "October"),
            ("11", "November"),
            ("12", "December"),
        ],
        required=True,
        
    )

    date = fields.Date(
        required=True,
        default=fields.Date.context_today,
    )

    segment1 = fields.Many2one('account.analytic.account',required=True,)
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        readonly=True,
    )
    line_ids = fields.One2many(
        "payroll.import.line",
        "payroll_import_id",
        string="Payroll Lines",
        copy=True,
    )
   
    bill_id = fields.Many2one(
        "account.move",
        string="Salary Bill",
        copy=False,
    )
    
    salary_move_ids = fields.One2many(
    "account.move",
    "payroll_import_id",
    string="Salary Bills",
    domain=[("payroll_document_type", "=", "salary")],
    )

    tax_move_ids = fields.One2many(
        "account.move",
        "payroll_import_id",
        string="Tax Vouchers",
        domain=[("payroll_document_type", "=", "tax")],
    )

    sso_move_ids = fields.One2many(
        "account.move",
        "payroll_import_id",
        string="SSO Vouchers",
        domain=[("payroll_document_type", "=", "sso")],
    )
    loan_move_ids = fields.One2many(
    "account.move",
    "payroll_import_id",
    string="Loan Bills",
    domain=[("payroll_document_type", "=", "loan")],
    )
    loan_move_count = fields.Integer(compute="_compute_move_counts")
    account_ids = fields.Many2many(
        'account.account', 'payroll_import_account_rel', 'import_id', 'account_id',
        string="Salary Component Accounts",
        help="Accounts exported as columns in the template. Import accepts only these.",
    )

    salary_move_count = fields.Integer(compute="_compute_move_counts")
    tax_move_count = fields.Integer(compute="_compute_move_counts")
    sso_move_count = fields.Integer(compute="_compute_move_counts")

    def copy(self, default=None):
        self.ensure_one()
        default = dict(default or {})

        today = fields.Date.context_today(self)
        month = int(self.month)
        for _step in range(12):
            month = month % 12 + 1
            exists = self.search_count([
                ("month", "=", str(month)),
                ("segment1", "=", self.segment1.id),
                ("date", ">=", fields.Date.to_date(f"{today.year}-01-01")),
                ("date", "<=", fields.Date.to_date(f"{today.year}-12-31")),
            ])
            if not exists:
                default.setdefault("month", str(month))
                break
        else:
            raise UserError(_("Payroll imports already exist for every month of %s.") % today.year)

        default.setdefault("date", today)
        default.setdefault("state", "draft")
        return super().copy(default)
    
    def _sheet_segments(self):
        """Segment columns shown in the sheet: every enabled plan except segment1."""
        self.ensure_one()
        company = self.company_id or self.env.company
        headers, fields_ = [], []
        for i in range(2, 11):
            field_name = f"segment{i}"
            plan = self.env["account.analytic.plan"].search(
                [("segments", "=", field_name)], limit=1)
            if plan and plan in company.allowed_analytic_plan_ids:
                headers.append(plan.name)
                fields_.append(field_name)
        return headers, fields_


    @api.depends(
        "salary_move_ids",
        "tax_move_ids",
        "sso_move_ids",
        "loan_move_ids"
    )
    def _compute_move_counts(self):
        for rec in self:
            rec.salary_move_count = len(rec.salary_move_ids)
            rec.tax_move_count = len(rec.tax_move_ids)
            rec.sso_move_count = len(rec.sso_move_ids)
            rec.loan_move_count = len(rec.loan_move_ids)
    
    @api.constrains("month", "date", "segment1")
    def _check_unique_payroll_month_year(self):
        for rec in self:
            if not rec.date or not rec.month:
                continue

            duplicate = self.search([
                ("id", "!=", rec.id),
                ("month", "=", rec.month),
                ("segment1", "=", rec.segment1.id),
                ("date", ">=", fields.Date.to_date(f"{rec.date.year}-01-01")),
                ("date", "<=", fields.Date.to_date(f"{rec.date.year}-12-31")),
            ], limit=1)

            if duplicate:
                raise ValidationError(_(
                    "A Payroll Import already exists for %s %s."
                ) % (
                    dict(self._fields["month"].selection)[rec.month],
                    rec.date.year,
                ))
            
    @api.model
    def get_views(self, views, options=None):
        
        res = super().get_views(views, options)
        
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        for view_type in ['form', 'list']:
            
            
            
            view_meta = res['views'].get(view_type)
            
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
           
            if not arch_str:
                continue

            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue

            for node in arch.xpath("//field"):
                
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = self.env["account.analytic.plan"].search(
                    [("segments", "=", field_name)],
                    limit=1,
                )

                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get("modifiers") or "{}")
                    except Exception:
                        modifiers = {}
                    modifiers["column_invisible"] = True
                    node.set("modifiers", json.dumps(modifiers))
                    continue

                # Rename Segment1 -> Organization (or plan name)
                node.set("string", plan.name or field_name.capitalize())
                # Check if this field is inside the line_ids one2many
                inside_line = bool(node.xpath("ancestor::field[@name='line_ids']"))

                # Special domain for line.segment1
                if inside_line and field_name == "segment1":
                    
                    continue

                allowed_field = f"allowed_{field_name}_ids"
                allowed_values = getattr(
                    user,
                    allowed_field,
                    self.env["account.analytic.account"],
                )

                allowed_ids = allowed_values.ids

                if allowed_ids:
                    node.set(
                        "domain",
                        f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]",
                    )
                else:
                    node.set(
                        "domain",
                        f"[('plan_id','=',{plan.id}),('block_entries','=',False)]",
                    )

            view_meta["arch"] = etree.tostring(arch, encoding="unicode")

        return res

    def _loan_bill_domain(self):
        self.ensure_one()
        return [
            ("move_type", "=", "in_invoice"),
            ("payroll_import_id", "=", self.id),
            ("payroll_document_type", "=", "loan"),
        ]

    def action_view_loan_bills(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_in_invoice_type"
        )
        action["domain"] = self._loan_bill_domain()

        context = action.get("context") or {}
        if isinstance(context, str):
            context = safe_eval(context)
        # drop default search filters that could hide these bills
        context = {k: v for k, v in context.items() if not k.startswith("search_default_")}
        action["context"] = context
        return action 

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        user = self.env.user

        if "segment1" in fields_list and user.segment1_id:
            res["segment1"] = user.segment1_id.id

        return res
    def action_reset_to_draft(self):
        self.write({"state": "draft"})

    def action_create_salary_bill(self):
        if self.salary_move_count:
            raise UserError(
                _("A Salary Bill has already been created for this payroll import.")
            )

        if self.tax_move_count:
            raise UserError(
                _("A Tax Bill has already been created for this payroll import.")
            )

        if self.sso_move_count:
            raise UserError(
                _("An SSO Bill has already been created for this payroll import.")
            )
        bill = self._create_salary_bill()
        self._create_tax_payment_voucher(bill)
        self._create_sso_bill()
        self._create_loan_bill()
        

       

        
    def _create_salary_bill(self):
        self.ensure_one()

        company = self.company_id or self.env.company

        # ------------------------------------------------------------------
        # Validation
        # ------------------------------------------------------------------
        if not company.enable_payroll_operations:
            raise UserError(_("Payroll Operations is not enabled in Settings."))

        if self.bill_id:
            raise UserError(_("Salary Bill has already been created."))

        # ------------------------------------------------------------------
        # Bill Type
        # ------------------------------------------------------------------
        salary_bill_type = self.env["bill.type"].search([
            ("bill_type", "=", "payroll_bill")
        ], limit=1)

        if not salary_bill_type:
            raise UserError(_("Salary Bill Type is not configured."))

        # ------------------------------------------------------------------
        # Purchase Journal
        # ------------------------------------------------------------------
        journal = self.env["account.journal"].search([
            ("type", "=", "purchase"),
            ("company_id", "=", company.id),
        ], limit=1)

        if not journal:
            raise UserError(_("No Purchase Journal found."))

        # ------------------------------------------------------------------
        # Common Partner
        # ------------------------------------------------------------------
        partner = self.env["res.partner"].search([
            ("is_common", "=", True),
        ], limit=1)

        if not partner:
            raise UserError(_("Please configure a Common Partner."))

        # ------------------------------------------------------------------
        # Create Vendor Bill
        # ------------------------------------------------------------------
        move_vals = {
            "move_type": "in_invoice",
            "partner_id": partner.id,
            "journal_id": journal.id,
            "invoice_date": fields.Date.context_today(self),
            "bill_type_id": salary_bill_type.id,
            "segment1": self.segment1.id,
            "invoice_origin": self.name,
            "payroll_import_id": self.id,
            "payroll_document_type": "salary",
        }

        bill = self.env["account.move"].create(move_vals)

        # ------------------------------------------------------------------
        # Payroll Totals
        # ------------------------------------------------------------------
        total_gross = sum(self.line_ids.mapped("gross_pay"))
        total_tax = sum(self.line_ids.mapped("tax_deduction"))
        total_employee = sum(self.line_ids.mapped("employee_contribution"))
        total_employer = sum(self.line_ids.mapped("employer_contribution"))
        total_loan = sum(self.line_ids.mapped("loan_repayment")) 

        # ------------------------------------------------------------------
        # Fetch Payroll Products
        # ------------------------------------------------------------------
        Product = self.env["product.product"]

        gross_product = Product.search([
            ("product_tmpl_id.payroll_component", "=", "gross_salary")
        ], limit=1)

        employer_expense_product = Product.search([
            ("product_tmpl_id.payroll_component", "=", "employer_expense")
        ], limit=1)

        tax_product = Product.search([
            ("product_tmpl_id.payroll_component", "=", "tax_liability")
        ], limit=1)

        employee_product = Product.search([
            ("product_tmpl_id.payroll_component", "=", "employee_contribution")
        ], limit=1)

        employer_product = Product.search([
            ("product_tmpl_id.payroll_component", "=", "employer_contribution")
        ], limit=1)

        loan_product = Product.search([
        ("product_tmpl_id.payroll_component", "=", "loan_repayment")
        ], limit=1)  

        missing = []

        if not gross_product:
            missing.append(_("Gross Salary"))
        if not employer_expense_product:
            missing.append(_("Employer Contribution Expense"))
        if not tax_product:
            missing.append(_("Tax Liability"))
        if not employee_product:
            missing.append(_("Employee Contribution"))
        if not employer_product:
            missing.append(_("Employer Contribution"))
        if total_loan and not loan_product:                               
            missing.append(_("Loan Repayment"))    

        if missing:
            raise UserError(
                _("Please configure the following payroll products:\n\n%s")
                % ("\n".join(missing))
            )

        # ------------------------------------------------------------------
        # Invoice Lines
        # Positive Amount -> Debit
        # Negative Amount -> Credit
        # ------------------------------------------------------------------
        invoice_lines = []
        if total_loan and not loan_product.property_account_expense_id.id: 
            raise UserError(_("Please configure the Loan Repayment account in Payroll settings."))

        if total_gross:
            gross_line = self.env["account.move.line"].new({
                "move_id": bill.id,
                "product_id": gross_product.id,
                "real_account_id":gross_product.property_account_expense_id.id,
                "quantity": 1,
                "price_unit": total_gross,
            })

            gross_line._inverse_product_id()

            vals = gross_line._convert_to_write(gross_line._cache)
            vals["price_unit"] = total_gross

            invoice_lines.append((0, 0, vals))

            # ---------------------------------------------------------------
            # Employer Contribution Expense
            # ---------------------------------------------------------------
        if total_employer:
            employer_line = self.env["account.move.line"].new({
                "move_id": bill.id,
                "product_id": employer_expense_product.id,
                "real_account_id":employer_expense_product.property_account_expense_id.id,
                "quantity": 1,
                "price_unit": total_employer,
            })

            employer_line._inverse_product_id()

            vals = employer_line._convert_to_write(employer_line._cache)
            vals["price_unit"] = total_employer

            invoice_lines.append((0, 0, vals))

        # ---------------------------------------------------------------
        # Tax Liability
        # ---------------------------------------------------------------
        if total_tax:
            invoice_lines.append((0, 0, {
                "product_id": tax_product.id,
                "name": tax_product.display_name,
                "quantity": 1,
                "price_unit": -total_tax,
                "account_id": company.payroll_tax_liability_account_id.id,
                "real_account_id": company.payroll_tax_liability_account_id.id,
            }))

        # ---------------------------------------------------------------
        # Employee Contribution
        # ---------------------------------------------------------------
        if total_employee:
            invoice_lines.append((0, 0, {
                "product_id": employee_product.id,
                "name": employee_product.display_name,
                "quantity": 1,
                "price_unit": -total_employee,
                "account_id": company.payroll_employee_contribution_account_id.id,
                "real_account_id": company.payroll_employee_contribution_account_id.id,
            }))

        # ---------------------------------------------------------------
        # Employer Contribution Liability
        # ---------------------------------------------------------------
        if total_employer:
            invoice_lines.append((0, 0, {
                "product_id": employer_product.id,
                "name": employer_product.display_name,
                "quantity": 1,
                "price_unit": -total_employer,
                "account_id": company.payroll_employer_contribution_account_id.id,
                "real_account_id": company.payroll_employer_contribution_account_id.id,
            }))

        if total_loan:
            invoice_lines.append((0, 0, {
                "product_id": loan_product.id,
                "name": loan_product.display_name,
                "quantity": 1,
                "price_unit": -total_loan,
                "account_id": loan_product.property_account_expense_id.id,
                "real_account_id": loan_product.property_account_expense_id.id,
            }))    

        

        bill.write({
            "invoice_line_ids": invoice_lines,
        })

        # ------------------------------------------------------------------
        # Link Bill
        # ------------------------------------------------------------------
        self.salary_move_ids = [(4, bill.id)]

        return {
            "type": "ir.actions.act_window",
            "name": _("Salary Bill"),
            "res_model": "account.move",
            "res_id": bill.id,
            "view_mode": "form",
            "target": "current",
        }

    def _create_tax_payment_voucher(self, bill):
        self.ensure_one()

        company = self.company_id or self.env.company

        tax_amount = sum(self.line_ids.mapped("tax_deduction"))
        if not tax_amount:
            return False

        
        bank_journal = False

        segment = self.segment1
        while segment and not bank_journal:
            bank_journal = self.env["account.journal"].search([
                ("type", "=", "bank"),
                ("payment_type", "=", "payment"),
                ("company_id", "=", company.id),
                ("segment1", "=", segment.id),
            ], limit=1)
            segment = segment.parent_id

        if not bank_journal:
            bank_journal = self.env["account.journal"].search([
                ("type", "=", "bank"),
                ("payment_type", "=", "payment"),
                ("company_id", "=", company.id),
                ("is_treasury", "=", True),
            ], limit=1)

        if not bank_journal:
            raise UserError(_(
                "Please configure a Bank Journal for the organization, one of its parent organizations, or a Treasury Bank Journal."
            ))

        tax_partner = self.env["res.partner"].search([
            ("is_tax_authority", "=", True),
        ], limit=1)

        if not tax_partner:
            raise UserError(_("Please configure a partner with 'Tax Authority' enabled."))
        move_vals = {
            "move_type": "entry",
            "journal_id": bank_journal.id,
            "partner_id": tax_partner.id,
            "date": fields.Date.context_today(self),
            "ref": _("Tax Transfer - %s") % self.name,
            "voucher":"True",
            # Populate header fields
            "segment1": self.segment1.id,
            "payroll_import_id": self.id,
            "payroll_document_type": "tax",
           
        }

        move = self.env["account.move"].create(move_vals)
        move.write({
            "line_ids": [
                (0, 0, {
                    "partner_id": tax_partner.id,
                    "name": move.ref,
                    "account_id": company.payroll_tax_liability_account_id.id,
                    
                    "debit": tax_amount,
                    "credit": 0.0,
                }),
                (0, 0, {
                    "partner_id": tax_partner.id,
                    "name": move.ref,
                    "account_id": company.payroll_tax_revenue_account_id.id,
                    "debit": 0.0,
                    "credit": tax_amount,
                }),
            ]
        })
       
       

        return move
    
    def _create_loan_bill(self):
        self.ensure_one()
        company = self.company_id or self.env.company

        total_loan = sum(self.line_ids.mapped("loan_repayment"))
        if not total_loan:
            return False

        loan_product = self.env["product.product"].search([
            ("product_tmpl_id.payroll_component", "=", "loan_repayment"),
        ], limit=1)
        if not loan_product:
            raise UserError(_("Please configure a product with Payroll Component 'Loan Repayment'."))

        loan_partner = self.env["res.partner"].search([
            ("is_common", "=", True),
        ], limit=1)  # adjust
        if not loan_partner:
            raise UserError(_("Please configure the Loan partner."))

        bill_type = self.env["bill.type"].search([("bill_type", "=", "contract_bill")], limit=1)       # adjust
        if not bill_type:
            raise UserError(_("The bill type 'Vendor Bill' is not configured."))

        return self.env["account.move"].with_company(company).create({
            "move_type": "in_invoice",
            "company_id": company.id,
            "partner_id": loan_partner.id,
            "invoice_date": fields.Date.context_today(self),
            "ref": "Loan Repayment - %s" % self.name,
            "segment1": self.segment1.id,
            "bill_type_id": bill_type.id,
            "payroll_import_id": self.id,
            "payroll_document_type": "loan",
            "invoice_line_ids": [(0, 0, {
                "product_id": loan_product.id,
                "name": loan_product.display_name,
                "quantity": 1.0,
                "price_unit": total_loan,
            })],
        }) 

    # def _create_sso_bill(self):
    #     self.ensure_one()

    #     company = self.company_id or self.env.company

    #     employee_amount = sum(self.line_ids.mapped("employee_contribution"))
    #     employer_amount = sum(self.line_ids.mapped("employer_contribution"))

    #     if not (employee_amount or employer_amount):
    #         return False

    #     sso_partner = self.env["res.partner"].search([("is_sso", "=", True)], limit=1)
    #     if not sso_partner:
    #         raise UserError(_("Please configure the SSO partner (Is SSO) to create the pension bill."))

    #     pension_product = self.env["product.product"].search([
    #         ("is_pension", "=", True),
    #         "|", ("company_id", "=", False), ("company_id", "=", company.id),
    #     ], limit=1)
    #     if not pension_product:
    #         raise UserError(_("Please configure a product with 'Pension' enabled."))

    #     pension_bill = self.env["bill.type"].search([("bill_type", "=", "pension_bill")], limit=1)
    #     if not pension_bill:
    #         raise UserError(_("The bill type 'Pension Bill' is not configured."))

    #     # one invoice line per contribution; zero amounts are skipped
    #     invoice_lines = []
    #     for label, amount, account in (
    #         ("Contribution from Employee", employee_amount,
    #         company.payroll_employee_contribution_account_id),
    #         ("Contribution from Employer", employer_amount,
    #         company.payroll_employer_contribution_account_id),
    #     ):
    #         if not amount:
    #             continue
    #         line_vals = {
    #             "product_id": pension_product.id,
    #             "name": label,
    #             "quantity": 1.0,
    #             "price_unit": amount,
    #         }
    #         if account:                                   # keep the accounts used by the old voucher
    #             line_vals["account_id"] = account.id
    #         invoice_lines.append((0, 0, line_vals))

    #     move_vals = {
    #         "move_type": "in_invoice",
    #         "company_id": company.id,
    #         "partner_id": sso_partner.id,
    #         "invoice_date": fields.Date.context_today(self),
    #         "ref": "SSO Transfer - %s" % self.name,
    #         "segment1": self.segment1.id,
    #         "bill_type_id": pension_bill.id,
    #         "payroll_import_id": self.id,
    #         "payroll_document_type": "sso",
    #         "invoice_line_ids": invoice_lines,
    #     }

    #     return self.env["account.move"].with_company(company).create(move_vals)
    def _create_sso_bill(self):
        self.ensure_one()
        company = self.company_id or self.env.company

        employee_amount = sum(self.line_ids.mapped("employee_contribution"))
        if not employee_amount:
            return False

        sso_partner = self.env["res.partner"].search([("is_sso", "=", True)], limit=1)
        if not sso_partner:
            raise UserError(_("Please configure the SSO partner (Is SSO) to create the pension bill."))

        pension_product = self.env["product.product"].search([
            ("is_pension", "=", True),
            "|", ("company_id", "=", False), ("company_id", "=", company.id),
        ], limit=1)
        if not pension_product:
            raise UserError(_("Please configure a product with 'Pension' enabled."))

        pension_bill = self.env["bill.type"].search([("bill_type", "=", "pension_bill")], limit=1)
        if not pension_bill:
            raise UserError(_("The bill type 'Pension Bill' is not configured."))

        line_vals = {
            "product_id": pension_product.id,
            "name": "Contribution from Employee",
            "quantity": 1.0,
            "price_unit": employee_amount,
        }
        account = company.payroll_employee_contribution_account_id
        if account:
            line_vals["account_id"] = account.id

        return self.env["account.move"].with_company(company).create({
            "move_type": "in_invoice",
            "company_id": company.id,
            "partner_id": sso_partner.id,
            "invoice_date": fields.Date.context_today(self),
            "ref": "SSO Transfer - %s" % self.name,
            "segment1": self.segment1.id,
            "bill_type_id": pension_bill.id,
            "payroll_import_id": self.id,
            "payroll_document_type": "sso",
            "invoice_line_ids": [(0, 0, line_vals)],
        })

    def action_view_salary_bills(self):
        self.ensure_one()

        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_in_invoice"
        )

        action["domain"] = [
            ("payroll_import_id", "=", self.id),
            ("payroll_document_type", "=", "salary"),
        ]

        return action


    def action_view_tax_vouchers(self):
        self.ensure_one()

        action = self.env["ir.actions.act_window"]._for_xml_id(
            "tbip_journal_voucher.action_journal_entry_payment_voucher"
        )

        action["domain"] = [
            ("payroll_import_id", "=", self.id),
            ("payroll_document_type", "=", "tax"),
        ]

        context = action.get("context") or {}
        if isinstance(context, str):
            context = safe_eval(context)

        context.pop("search_default_misc_filter", None)

        action["context"] = context

        return action

    def _sso_bill_domain(self):
        """Pension bills created from this payroll import."""
        self.ensure_one()
        return [
            ("move_type", "=", "in_invoice"),
            ("payroll_import_id", "=", self.id),
            ("payroll_document_type", "=", "sso"),
            ("bill_type_id.bill_type", "=", "pension_bill"),
        ]

    def action_view_sso_vouchers(self):
        self.ensure_one()

        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_in_invoice_type"
        )
        action["domain"] = self._sso_bill_domain()

        context = action.get("context") or {}
        if isinstance(context, str):
            context = safe_eval(context)

        # drop default search filters that could hide these bills
        context = {k: v for k, v in context.items() if not k.startswith("search_default_")}

        action["context"] = context
        return action
    # def action_view_sso_vouchers(self):
    #     self.ensure_one()

    #     action = self.env["ir.actions.act_window"]._for_xml_id(
    #         "tbip_journal_voucher.action_journal_entry_payment_voucher"
    #     )

    #     action["domain"] = [
    #         ("payroll_import_id", "=", self.id),
    #         ("payroll_document_type", "=", "sso"),
    #     ]

    #     context = action.get("context") or {}
    #     if isinstance(context, str):
    #         context = safe_eval(context)

    #     context.pop("search_default_misc_filter", None)

    #     action["context"] = context

    #     return action
    
    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = seq.next_by_code("payroll.import") or _("New")
        return super().create(vals_list)
    
    def action_download_payroll_line_template(self):
        self.ensure_one()

        if not self.account_ids:
            raise UserError(_("Select the salary component accounts before exporting the template."))
        accounts = self.account_ids.sorted(lambda a: a.code or "")
        account_headers = [f"{a.code} {a.name}" for a in accounts]   # code first: import matches on it

        wb = Workbook()

        # ------------------------------------------------------------------
        # Payroll Sheet
        # ------------------------------------------------------------------
        ws = wb.active
        ws.title = "Payroll Import"

        # Organization (segment1) is not in the sheet: it is taken from the employee
        segment_headers, enabled_segments = self._sheet_segments()

        headers = [
            "Fiscal Year",
            "Date",
            "Employee No",
            *segment_headers,
            *account_headers,
            "Tax Deduction",
            "From Employee",
            "From Employer",
            "Loan Repayment",  
            "Net Salary Payable",
            "Bank Account",
        ]

        # ------------------------------------------------------------------
        # Styles
        # ------------------------------------------------------------------
        header_fill = PatternFill(fill_type="solid", fgColor="4472C4")
        header_font = Font(bold=True, color="FFFFFF", size=11)
        header_alignment = Alignment(horizontal="center", vertical="center")
        thin = Side(style="thin", color="D9D9D9")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        # ------------------------------------------------------------------
        # Header Row
        # ------------------------------------------------------------------
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border

        ws.row_dimensions[1].height = 22

        # ------------------------------------------------------------------
        # Column Widths
        # ------------------------------------------------------------------
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 22

        ws.column_dimensions["A"].width = 18
        ws.column_dimensions["B"].width = 15
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions[get_column_letter(len(headers))].width = 30

        ws.freeze_panes = "A2"

        # ------------------------------------------------------------------
        # Existing Payroll Lines
        # ------------------------------------------------------------------
        row = 2

        for line in self.line_ids:
            values = [
                line.fiscal_year_id.name if line.fiscal_year_id else "",
                line.date,
                line.employee_id.employee_no if line.employee_id else "",
            ]

            # Dynamic segments (segment1 is not exported)
            for field_name in enabled_segments:
                segment = line[field_name]
                values.append(segment.code if segment else "")

            # one amount per account column, taken from the line's component_json
            components = line.component_json or {}
            for account in accounts:
                values.append(components.get(str(account.id)) or "")

            values.extend([
                line.tax_deduction,
                line.employee_contribution,
                line.employer_contribution,
                line.loan_repayment, 
                line.net_salary_payable,
                line.bank_account_id.acc_number if line.bank_account_id else "",
            ])

            for col, value in enumerate(values, 1):
                cell = ws.cell(row=row, column=col)
                cell.value = value
                cell.border = border

            row += 1

        # ------------------------------------------------------------------
        # Protect Bank Account Column
        # ------------------------------------------------------------------
        last_col = len(headers)

        for col in range(1, last_col):
            ws.cell(row=row, column=col).protection = Protection(locked=False)

        ws.cell(row=row, column=last_col).protection = Protection(locked=True)

        # ------------------------------------------------------------------
        # Instructions Sheet
        # ------------------------------------------------------------------
        ins = wb.create_sheet("Instructions")

        ins["A1"] = "Payroll Import Instructions"
        ins["A1"].font = Font(bold=True, size=14, color="1F4E78")

        instructions = [
            "1. Do not modify the column headers.",
            "2. Employee No must already exist in the system.",
            "3. Segment values must exactly match the Analytic Account codes.",
            "4. Existing rows can be modified.",
            "5. New payroll lines can be added below the existing rows.",
            "6. Blank rows are ignored during import.",
            "7. The Bank Account column is read-only.",
            "8. Enter the amount for each salary account column. Gross Pay is calculated "
            "automatically as the total of these columns.",
            "9. The organization is taken from the employee. Only active employees under the "
            "payroll organization are accepted, and pensioners are rejected."
            "10. Loan Repayment is deducted from the net salary. Net Salary Payable is calculated automatically.",
        ]

        for i, text in enumerate(instructions, start=3):
            ins.cell(row=i, column=1).value = text

        ins.column_dimensions["A"].width = 100

        # ------------------------------------------------------------------
        # Download
        # ------------------------------------------------------------------
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Payroll_Import_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }
        
    def action_open_export_template_wizard(self):
        self.ensure_one()
        wiz = self.env['payroll.export.account.wizard'].create({
            'import_id': self.id,
            'account_ids': [(6, 0, self.account_ids.ids)],   # preselect last used accounts
        })
        return {'type': 'ir.actions.act_window', 'res_model': 'payroll.export.account.wizard',
                'res_id': wiz.id, 'view_mode': 'form', 'target': 'new'}    

    # def action_download_payroll_line_template(self):
        self.ensure_one()

        wb = Workbook()

        # ------------------------------------------------------------------
        # Payroll Sheet
        # ------------------------------------------------------------------

        ws = wb.active
        ws.title = "Payroll Import"

        company = self.company_id or self.env.company

        # Dynamic Segment Labels
        
        segment_headers = []
        enabled_segments = []

        for i in range(1, 11):
            field_name = f"segment{i}"

            plan = self.env["account.analytic.plan"].search(
                [("segments", "=", field_name)],
                limit=1,
            )

            if plan and plan in company.allowed_analytic_plan_ids:
                segment_headers.append(plan.name)
                enabled_segments.append(field_name)
        headers = [
            "Fiscal Year",
            "Date",
            "Employee No",
            *segment_headers,
            "Gross Pay",
            "Tax Deduction",
            "From Employee",
            "From Employer",
            "Net Salary Payable",
            "Bank Account",
        ]

        # ------------------------------------------------------------------
        # Styles
        # ------------------------------------------------------------------

        header_fill = PatternFill(
            fill_type="solid",
            fgColor="4472C4",
        )

        header_font = Font(
            bold=True,
            color="FFFFFF",
            size=11,
        )

        header_alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

        thin = Side(style="thin", color="D9D9D9")

        border = Border(
            left=thin,
            right=thin,
            top=thin,
            bottom=thin,
        )

        # ------------------------------------------------------------------
        # Header Row
        # ------------------------------------------------------------------

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border

        ws.row_dimensions[1].height = 22

        # ------------------------------------------------------------------
        # Column Widths
        # ------------------------------------------------------------------

        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 22

        ws.column_dimensions["A"].width = 18
        ws.column_dimensions["B"].width = 15
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions[get_column_letter(len(headers))].width = 30

        ws.freeze_panes = "A2"

        # ------------------------------------------------------------------
        # Existing Payroll Lines
        # ------------------------------------------------------------------

        row = 2

        for line in self.line_ids:

            values = [
                line.fiscal_year_id.name if line.fiscal_year_id else "",
                line.date,
                line.employee_id.employee_no if line.employee_id else "",
            ]

            # Dynamic Segments
            for field_name in enabled_segments:
                segment = line[field_name]
                values.append(segment.code if segment else "")

            values.extend([
                line.gross_pay,
                line.tax_deduction,
                line.employee_contribution,
                line.employer_contribution,
                line.net_salary_payable,
                line.bank_account_id.acc_number if line.bank_account_id else "",
            ])

            for col, value in enumerate(values, 1):
                cell = ws.cell(row=row, column=col)
                cell.value = value
                cell.border = border

            row += 1

        # ------------------------------------------------------------------
        # Protect Bank Account Column
        # ------------------------------------------------------------------

        last_col = len(headers)

        for col in range(1, last_col):
            ws.cell(row=row, column=col).protection = Protection(locked=False)

        ws.cell(row=row, column=last_col).protection = Protection(locked=True)

        # ------------------------------------------------------------------
        # Instructions Sheet
        # ------------------------------------------------------------------

        ins = wb.create_sheet("Instructions")

        ins["A1"] = "Payroll Import Instructions"
        ins["A1"].font = Font(
            bold=True,
            size=14,
            color="1F4E78",
        )

        instructions = [
            "1. Do not modify the column headers.",
            "2. Employee No must already exist in the system.",
            "3. Segment values must exactly match the Analytic Account names.",
            "4. Existing rows can be modified.",
            "5. New payroll lines can be added below the existing rows.",
            "6. Blank rows are ignored during import.",
            "7. The Bank Account column is read-only.",
        ]

        for i, text in enumerate(instructions, start=3):
            ins.cell(row=i, column=1).value = text

        ins.column_dimensions["A"].width = 100

        # ------------------------------------------------------------------
        # Download
        # ------------------------------------------------------------------

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Payroll_Import_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })

        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    def action_open_payroll_import_wizard(self):
        self.ensure_one()

        return {
            "name": "Import Payroll",
            "type": "ir.actions.act_window",
            "res_model": "payroll.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_payroll_import_id": self.id,
            },
        }

class PayrollImportLine(models.Model):
    _name = "payroll.import.line"
    _description = "Payroll Import Line"
    _order = "id"

    payroll_import_id = fields.Many2one(
        "payroll.import",
        required=True,
        ondelete="cascade",
    )

    fiscal_year_id = fields.Many2one("account.fiscal.year", string="Fiscal Year",required=True,)

    date = fields.Date()

    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
    )
    loan_repayment = fields.Monetary(currency_field="currency_id", string="Loan Repayment")

    @api.depends("gross_pay", "tax_deduction", "employee_contribution", "loan_repayment")   # + loan_repayment
    def _compute_net_salary_payable(self):
        for rec in self:
            rec.net_salary_payable = (
                (rec.gross_pay or 0.0)
                - (rec.tax_deduction or 0.0)
                - (rec.employee_contribution or 0.0)
                - (rec.loan_repayment or 0.0)                                              # new
            )

    @api.constrains("loan_repayment", "gross_pay", "tax_deduction", "employee_contribution")
    def _check_loan_repayment(self):
        for rec in self:
            if rec.loan_repayment < 0:
                raise ValidationError(_("Loan Repayment cannot be negative."))
            available = (rec.gross_pay or 0.0) - (rec.tax_deduction or 0.0) - (rec.employee_contribution or 0.0)
            if rec.loan_repayment and rec.currency_id.compare_amounts(rec.loan_repayment, available) > 0:
                raise ValidationError(_(
                    "Loan Repayment (%(loan)s) cannot exceed the net salary before loan (%(avail)s) for %(emp)s.",
                    loan=rec.loan_repayment, avail=available, emp=rec.employee_id.display_name))
            
    def _domain_segment1(self):
        print("=======================================",self.payroll_import_id)
        if self.payroll_import_id and self.payroll_import_id.segment1:
            return [
                ("id", "child_of", self.payroll_import_id.segment1.id),
                ("block_entries", "=", False),
            ]

        

    
    segment1 = fields.Many2one('account.analytic.account',)
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    
    currency_id = fields.Many2one(
        "res.currency",
        related="payroll_import_id.company_id.currency_id",
        store=True,
        readonly=True,
    )

    # gross_pay = fields.Monetary(
    #     currency_field="currency_id",
    #     string="Gross Pay",
    # )

    tax_deduction = fields.Monetary(
        currency_field="currency_id",
        string="Tax Deduction",
    )

    employee_contribution = fields.Monetary(
        currency_field="currency_id",
        string="SSO From Employee",
    )

    employer_contribution = fields.Monetary(
        currency_field="currency_id",
        string="SSO From Employer",
    )

    net_salary_payable = fields.Monetary(
        string="Net Salary Payable",
        currency_field="currency_id",
        compute="_compute_net_salary_payable",
        store=True,
    )

    bank_account_id = fields.Many2one(
        "res.partner.bank",
        string="Bank",
        related="employee_id.bank_account_id",
        store=True,
        readonly=True,
    )

   
    segment1_domain = fields.Char(
        compute="_compute_segment1_domain",
        readonly=True,
        store=False,
    )
    allowed_account_ids = fields.Many2many(
        related='payroll_import_id.account_ids', string="Allowed Accounts",
    )
    component_json = fields.Json(string="Salary Components")   # {"<account_id>": amount}
    components_summary = fields.Char(compute='_compute_components_summary')

    gross_pay = fields.Monetary(
        currency_field="currency_id",
        string="Gross Pay",
        compute='_compute_gross_pay',
        store=True,
        readonly=False,
    )
    parent_state = fields.Selection(related='payroll_import_id.state', string="Payroll State")

    @api.depends('component_json')
    def _compute_gross_pay(self):
        for line in self:
            if line.component_json:        # lines without components keep their manual gross pay
                line.gross_pay = sum(float(v or 0) for v in line.component_json.values())

    @api.depends('component_json')
    def _compute_components_summary(self):
        ids = {int(k) for line in self for k in (line.component_json or {})}
        accounts = {a.id: a for a in self.env['account.account'].browse(ids)}
        for line in self:
            line.components_summary = " | ".join(
                f"{accounts[int(k)].name}: {float(v):,.2f}"
                for k, v in (line.component_json or {}).items()
                if v and int(k) in accounts
            )

    @api.constrains('component_json')
    def _check_component_json(self):
        for line in self:
            allowed = set(line.payroll_import_id.account_ids.ids)
            for key, value in (line.component_json or {}).items():
                if not str(key).isdigit() or int(key) not in allowed:
                    raise ValidationError(_(
                        "Salary component account %s is not selected for this payroll.", key))
                try:
                    float(value or 0)
                except (TypeError, ValueError):
                    raise ValidationError(_("Invalid amount for a salary component."))
                

    @api.depends("gross_pay", "tax_deduction", "employee_contribution", "loan_repayment")
    def _compute_net_salary_payable(self):
        for rec in self:
            rec.net_salary_payable = (
                (rec.gross_pay or 0.0)
                - (rec.tax_deduction or 0.0)
                - (rec.employee_contribution or 0.0)
                - (rec.loan_repayment or 0.0)
            )
    @api.depends("payroll_import_id.segment1")
    def _compute_segment1_domain(self):
        for rec in self:
            if rec.payroll_import_id.segment1:
                rec.segment1_domain = str([
                    ("id", "child_of", rec.payroll_import_id.segment1.id),
                    ("block_entries", "=", False),
                ])
            else:
                rec.segment1_domain = str([
                    ("block_entries", "=", False),
                ])

class PayrollImportLineAmount(models.Model):
    _name = 'payroll.import.line.amount'
    _description = 'Payroll Import Line Component'

    line_id = fields.Many2one('payroll.import.line', required=True, ondelete='cascade', index=True)
    account_id = fields.Many2one('account.account', required=True)
    currency_id = fields.Many2one(related='line_id.currency_id')
    amount = fields.Monetary(currency_field='currency_id')

    _sql_constraints = [
        ('line_account_uniq', 'unique(line_id, account_id)',
         "An account can only appear once per payroll line."),
    ]                