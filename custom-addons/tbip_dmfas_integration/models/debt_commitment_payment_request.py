from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import io
import base64
import re

from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval

from markupsafe import Markup

import logging

_logger = logging.getLogger(__name__)

class DebtCommitmentPaymentRequest(models.Model):
    _name = 'debt.commitment.payment.request'
    _description = 'Draft Loan Repayment Bill'
    _rec_name = 'payment_request_id'
    _table = 'payment_request_staging'

    _inherit = ['mail.thread', 'mail.activity.mixin', 'debt.commitment.summary.mixin']

    debt_service_schedule_id = fields.Char(string="Debt Schedule", tracking=True)
    payment_request_id = fields.Char(string="Payment Request ID", readonly=True, copy=False, index=True)
    loan_reference_number = fields.Char(tracking=True)
    due_date = fields.Date(tracking=True)

    days_overdue = fields.Integer(
        string="Days Overdue", compute="_compute_due_status")
    due_status = fields.Char(
        string="Due Status", compute="_compute_due_status")


    lender_name = fields.Char(translate=True, tracking=True)
    lender_country = fields.Char(tracking=True)
    lender_address = fields.Char(translate=True, tracking=True)
    lender_bank_name = fields.Char(translate=True, tracking=True)
    lender_bank_branch = fields.Char(translate=True, tracking=True)
    lender_bank_swift_code = fields.Char(tracking=True)
    lender_bank_account_number = fields.Char(tracking=True)
    lender_bank_iban_number = fields.Char(tracking=True)

    currency = fields.Char()
    principal_amount = fields.Monetary(tracking=True)
    interest_amount = fields.Monetary(tracking=True)
    penalty_amount = fields.Monetary(tracking=True)
    total_amount = fields.Monetary(compute="_compute_total_amount", store=True)
    currency_id = fields.Many2one('res.currency')

    timestamp = fields.Datetime(string="Timestamp", related="create_date", store=True, readonly=True)

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Selected for Processing'),
        ('processed', 'Processed'),
        ('error', 'Error'),
    ], default='draft', tracking=True)

    error_message = fields.Text(tracking=True)

    debt_schedule_id = fields.Many2one('debt.commitment.schedule', string='Debt Schedule ID')
    vendor_bill_id = fields.Many2one('account.move', string='Vendor Bill')
    payment_id = fields.Many2one('account.payment', string='Payment')
    partner_id = fields.Many2one('res.partner', string='Vendor', domain="[('is_lending_agencies', '=', True)]",)

    vendor_bill_count = fields.Integer(compute='_compute_counts')
    payment_count = fields.Integer(compute='_compute_counts')

    payment_status = fields.Selection(
        related='vendor_bill_id.payment_state', string='Payment Status',
        store=True, readonly=True)

    principal_account_id = fields.Many2one("account.account", string="Principal Account")
    interest_account_id = fields.Many2one("account.account", string="Interest Account")
    penalty_account_id = fields.Many2one("account.account", string="Penalty Account")

    company_currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id)
    exchange_rate = fields.Float(string="Exchange Rate")
    principal_amount_lak = fields.Monetary(string="Principal Amount", currency_field="company_currency_id")
    interest_amount_lak = fields.Monetary(string="Interest Amount", currency_field="company_currency_id")
    penalty_amount_lak = fields.Monetary(string="Penalty Amount", currency_field="company_currency_id")
    total_amount_lak = fields.Monetary(string="Total Amount", currency_field="company_currency_id")

    loan_start_date = fields.Date(string="Loan Start Date", tracking=True)
    loan_end_date = fields.Date(string="Loan End Date", tracking=True)
    borrowing_duration = fields.Integer(
        string="Borrowing Duration (Days)",
        compute="_compute_borrowing_duration",
        store=True,
        tracking=True,
    )

    sanction_order_number = fields.Char(string="Sanction Order Number", tracking=True)
    attachment_ids = fields.Many2many(
        "ir.attachment",
        "payment_request_attachment_rel",
        "debt_commitment_payment_req_id",
        "attachment_id",
        string="Supporting Documents",
    )

    loan_type = fields.Selection([
        ('opening_market_borrowing', 'Opening Market Borrowing'),
        ('negotiated_loans', 'Negotiated Loans'),
        ('investment_loan', 'Investment Loan'),
        ('subsidy_loan', 'Subsidy Loan'),
        ('term_loan', 'Term Loan'),
    ], default='opening_market_borrowing', string="Loan Type", tracking=True)

    borrowing_terms = fields.Text(string="Borrowing Terms", tracking=True)

    summary_log_ids = fields.One2many(
        "debt.commitment.summary.log",
        "res_id",
        string="Summary Log",
        domain=lambda self: [("res_model", "=", self._name)],
        readonly=True,
    )

    partner_bank_id = fields.Many2one(
        "res.partner.bank",
        string="Creditor Bank Account",
        domain="[('partner_id', '=', partner_id)]",
        tracking=True,
    )
    partner_bank_name = fields.Char(related="partner_bank_id.bank_id.name", string="Bank")
    partner_bank_bic = fields.Char(related="partner_bank_id.bank_id.bic", string="SWIFT/BIC")

    debt_detail_id = fields.Many2one('debt.details',string="Contract")

    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account', related='debt_detail_id.segment2',store=True,)
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account', related='debt_detail_id.segment4',store=True,)
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')
    


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    

    # ------------------------------------------------------------------
    # CRUD / computes
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create payment request records and notify users belonging
        to the configured security groups.
        """    
        Details = self.env['debt.details']
        for vals in vals_list:
            ref = (vals.get('loan_reference_number') or '').strip()
            if ref and not vals.get('debt_detail_id'):
                vals['debt_detail_id'] = Details._find_from_ref(ref).id or False
            if vals.get("payment_request_id"):
                continue

            request_date = vals.get("due_date")
            if not request_date:
                raise ValidationError(_("Due Date is required to generate Payment Request ID."))

            year = fields.Date.to_date(request_date).year
            sequence_code = f"debt.commitment.payment.request.{year}"

            sequence = self.env["ir.sequence"].search([("code", "=", sequence_code)],limit=1,)

            if not sequence:
                sequence = self.env["ir.sequence"].create({
                    "name": f"Payment Request {year}",
                    "code": sequence_code,
                    "prefix": f"PR/{year}/",
                    "padding": 5,
                    "company_id": False,
                })

            vals["payment_request_id"] = sequence.next_by_id()

        # Create all records first.
        records = super().create(vals_list)

        # Notify the required users after successful creation.
        records._notify_payment_request_groups()

        return records
    
    def write(self, vals):
        if vals.get('loan_reference_number') and 'debt_detail_id' not in vals:
            vals['debt_detail_id'] = self.env['debt.details']._find_from_ref(
                vals['loan_reference_number']).id or False
        return super().write(vals)

    @api.onchange('debt_detail_id')
    def _onchange_debt_detail_id(self):
        if self.debt_detail_id:
            self.loan_reference_number = self.debt_detail_id.name

    def _notify_payment_request_groups(self):
        """Notify users in the configured groups about new loan repayment bills."""

        group_xmlids = [
            "tbip_dmfas_integration.group_director_general",
            "tbip_dmfas_integration.group_state_budget_director",
            "tbip_dmfas_integration.group_director_national_treasury",
        ]

        # Collect users from all configured groups.
        users = self.env["res.users"]

        for group_xmlid in group_xmlids:
            group = self.env.ref(group_xmlid, raise_if_not_found=False)

            if not group:
                _logger.warning("Notification group not found: %s",group_xmlid,)
                continue

            group_users = group.users.filtered(lambda user: user.active and user.partner_id)

            users |= group_users

            _logger.info("Loan repayment notification group: %s | Users: %s",group_xmlid,group_users.mapped("name"),)

        users = users.filtered(lambda user: user.active and user.partner_id)

        if not users:
            _logger.warning("No active users found for loan repayment notifications.")
            return

        # Remove duplicate recipient partners.
        partners = users.mapped("partner_id")

        for rec in self:
            subject = _("New Loan Repayment Bill Created")

            body = _(
                "<p>A new Loan Repayment Bill has been created.</p>"
                "<p>Please find the details below:</p>"
                "<ul>"
                "<li><strong>Payment Request ID:</strong> %s</li>"
                "<li><strong>Debt Schedule:</strong> %s</li>"
                "<li><strong>Creditor:</strong> %s</li>"
                "<li><strong>Due Date:</strong> %s</li>"
                "<li><strong>Total Amount:</strong> %s</li>"
                "</ul>"
            ) % (
                rec.payment_request_id or "-",
                rec.debt_service_schedule_id or "-",
                rec.lender_name or "-",
                fields.Date.to_string(rec.due_date) if rec.due_date else "-",
                rec.total_amount or 0.0,
            )

            try:
                # Create a notification message associated with this record.          
                message = rec.sudo().message_post(
                    body=Markup(body),
                    subject=subject,
                    message_type="notification",
                    subtype_xmlid="mail.mt_note",
                    partner_ids=partners.ids,
                )
                
                _logger.info(
                    "Loan repayment notification created. "
                    "Payment Request: %s | Message ID: %s | Recipients: %s",rec.payment_request_id,message.id,users.mapped("name"),)

            except Exception:
                _logger.exception("Failed to notify users about Payment Request: %s",rec.payment_request_id,)
                raise

    @api.depends("loan_start_date", "loan_end_date")
    def _compute_borrowing_duration(self):
        for record in self:
            if record.loan_start_date and record.loan_end_date:
                record.borrowing_duration = (
                    record.loan_end_date - record.loan_start_date
                ).days
            else:
                record.borrowing_duration = 0
    
    @api.depends("principal_amount", "interest_amount", "penalty_amount")
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = (
                (rec.principal_amount or 0.0)
                + (rec.interest_amount or 0.0)
                + (rec.penalty_amount or 0.0)
            )

    def _compute_counts(self):
        for rec in self:
            rec.vendor_bill_count = 1 if rec.vendor_bill_id else 0
            rec.payment_count = 1 if rec.payment_id else 0
    

    @api.depends("due_date", "payment_status")
    def _compute_due_status(self):
        for rec in self:
            # Today in the current user's timezone (not the server's)
            today = fields.Date.context_today(rec)

            if rec.payment_status == "paid":
                rec.days_overdue = 0
                rec.due_status = _("Paid")
                continue

            if not rec.due_date:
                rec.days_overdue = 0
                rec.due_status = False
                continue

            delta = (today - rec.due_date).days
            rec.days_overdue = delta

            if delta > 0:
                if delta == 1:
                    rec.due_status = _("Overdue by 1 day")
                else:
                    rec.due_status = _("Overdue by %s days") % delta
            elif delta == 0:
                rec.due_status = _("Due today")
            else:
                days_left = abs(delta)
                if days_left == 1:
                    rec.due_status = _("Due in 1 day")
                else:
                    rec.due_status = _("Due in %s days") % days_left


    def _update_lak_amounts(self):
        self.ensure_one()

        if not self.currency_id:
            raise ValidationError(_("Currency is missing."))

        if self.currency_id == self.env.company.currency_id:
            return {
                "exchange_rate": 1.0,
                "principal_amount_lak": self.principal_amount,
                "interest_amount_lak": self.interest_amount,
                "penalty_amount_lak": self.penalty_amount,
                "total_amount_lak": self.total_amount,
            }

        rate = self.env["res.currency.rate"].search([
            ("currency_id", "=", self.currency_id.id),
            ("name", "<=", self.due_date),
        ], order="name desc", limit=1)
        if not rate:
            raise ValidationError(_("No exchange rate found for %s on %s") % (
                self.currency_id.name, self.due_date))

        r = rate.inverse_company_rate
        return {
            "exchange_rate": r,
            "principal_amount_lak": self.principal_amount * r,
            "interest_amount_lak": self.interest_amount * r,
            "penalty_amount_lak": self.penalty_amount * r,
            "total_amount_lak": self.total_amount * r,
        }

    # ------------------------------------------------------------------
    # STEP 1: VALIDATE  (+ link to Debt Schedule)
    # ------------------------------------------------------------------

    def action_validate(self):
        for rec in self:
            errors = []

            if not rec.debt_service_schedule_id:
                errors.append("Schedule ID is required")
            else:
                # DMFAS sends no Payment_Request_ID, so Schedule_ID is the
                # only natural key. One schedule -> one payment request.
                # This stops a resent/duplicate payload from creating a
                # second vendor bill for the same repayment.
                duplicate = self.search([
                    ('id', '!=', rec.id),
                    ('debt_service_schedule_id', '=', rec.debt_service_schedule_id),
                    ('state', 'in', ['validated', 'processed']),
                ], limit=1)
                if duplicate:
                    errors.append(
                        "A Payment Request for Schedule '%s' already exists (%s)" % (
                            rec.debt_service_schedule_id, duplicate.payment_request_id))

            if not rec.loan_reference_number:
                errors.append("Loan Reference Number is required")
            if not rec.lender_name:
                errors.append("Creditor Name is required")
            if not rec.due_date:
                errors.append("Due Date is required")

            if not rec.currency_id:
                if not rec.currency:
                    errors.append("Currency is required")
                else:
                    currency = self.env["res.currency"].search(
                        [("name", "=", rec.currency.strip())], limit=1)
                    if not currency:
                        errors.append(f"Currency '{rec.currency}' does not exist.")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.currency}' is inactive.")
                    else:
                        rec.currency_id = currency.id

            if not rec.principal_account_id:
                errors.append("Principal Account is required")
            if not rec.interest_account_id:
                errors.append("Interest Account is required")
            # Penalty account only needed when a penalty is actually billed
            if rec.penalty_amount and rec.penalty_amount > 0 and not rec.penalty_account_id:
                errors.append("Penalty Account is required when Penalty Amount is greater than zero")

            if rec.total_amount <= 0:
                errors.append("Total Amount must be greater than zero")

            # Payment Request and its Debt Schedule must belong to the same loan contract
            if rec.debt_service_schedule_id and rec.loan_reference_number:
                schedule = self.env["debt.commitment.schedule"].search([
                    ("debt_service_schedule_id", "=", rec.debt_service_schedule_id),
                ], limit=1)
                if schedule and schedule.loan_reference_number != rec.loan_reference_number:
                    errors.append(
                        "Contract ID '%s' does not match Debt Schedule '%s' (Contract '%s')" % (
                            rec.loan_reference_number, rec.debt_service_schedule_id,
                            schedule.loan_reference_number))
                    
            if rec.lender_name and (rec.lender_bank_account_number or rec.lender_bank_iban_number):
                partner, bank, bank_error = rec._resolve_creditor_bank()
                if partner:
                    rec.partner_id = partner.id
                if bank_error:
                    errors.append(bank_error)
                else:
                    rec.partner_bank_id = bank.id
            else:
                errors.append("Beneficiary Account No or IBAN is required")

            if not errors:
                try:
                    rec.write(rec._update_lak_amounts())
                except Exception as e:
                    errors.append(str(e))

            if errors:
                rec.write({'state': 'error', 'error_message': '\n'.join(errors)})
            else:
                rec.write({'state': 'validated', 'error_message': False})
                rec._link_debt_schedule()

    def _link_debt_schedule(self):
        for rec in self:
            if not rec.debt_service_schedule_id:
                continue
            schedule = self.env["debt.commitment.schedule"].search([
                ("debt_service_schedule_id", "=", rec.debt_service_schedule_id),
            ], limit=1)
            rec.debt_schedule_id = schedule.id if schedule else False
    
    def _resolve_creditor_bank(self):
        """Returns (partner, bank_account, error_message)."""
        self.ensure_one()
        Partner = self.env["res.partner"]
        Bank = self.env["res.partner.bank"]

        ## 1) Partner: the one picked manually, else via lender record, else by name
        partner = self.partner_id
        if not partner:
            lender = self.env["debt.commitment.lender.granter"].search([
                ("legal_name", "=", self.lender_name),
                ("partner_id", "!=", False),
            ], limit=1)
            partner = lender.partner_id if lender else Partner.search(
                [("name", "=", self.lender_name)], limit=1)
        if not partner:
            return Partner, Bank, _(
                "Creditor '%s' not found. Process the Lender/Granter first."
            ) % self.lender_name

        # 2) Bank account of that partner
        candidates = [self.lender_bank_account_number, self.lender_bank_iban_number]
        for value in filter(None, candidates):
            # Same cleanup Odoo uses: remove spaces/dashes, uppercase
            sanitized = re.sub(r"\W+", "", value).upper()
            bank = Bank.search([
                ("partner_id", "=", partner.id),
                ("sanitized_acc_number", "=", sanitized),
            ], limit=1)
            if bank:
                return partner, bank, False

        return partner, Bank, _(
            "No bank account '%s' found for creditor '%s'."
        ) % (self.lender_bank_account_number or self.lender_bank_iban_number or "-", partner.name)


    def action_process(self):
        for rec in self:
            rec.state = 'processed'

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------

    def action_view_vendor_bill(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vendor Bill',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.vendor_bill_id.id,
            'target': 'current',
        }

    def action_view_payment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Payment',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': self.payment_id.id,
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # STEP 2: CHECK COMMITMENT EXISTS / HAS BALANCE
    # ------------------------------------------------------------------

    def _lak_components(self):
        self.ensure_one()
        return [
            ("Principal", self.principal_account_id, self.principal_amount_lak),
            ("Interest", self.interest_account_id, self.interest_amount_lak),
            ("Penalty", self.penalty_account_id, self.penalty_amount_lak),
        ]

    def _pending_amount(self, debt_schedule, label):
        """
        Amount (LAK) already claimed against the commitment by OTHER Payment
        Requests of the same schedule whose bill exists but whose commitment
        has not been reversed yet. Prevents two requests from spending the
        same commitment before the first bill is posted.
        """
        self.ensure_one()
        field_name = {
            "Principal": "principal_amount_lak",
            "Interest": "interest_amount_lak",
            "Penalty": "penalty_amount_lak",
        }[label]

        others = self.search([
            ("debt_schedule_id", "=", debt_schedule.id),
            ("id", "!=", self.id),
            ("state", "=", "processed"),
            ("vendor_bill_id", "!=", False),
        ])
        total = 0.0
        for other in others:
            if other.vendor_bill_id.state == "cancel":
                continue
            if other._lifecycle_done("commitment_reversal"):
                continue
            total += other[field_name] or 0.0
        return total

    def _validate_commitment(self, debt_schedule):
        """
        Commitment must exist for Principal / Interest with enough remaining balance.
        Penalty is optional in the schedule: if no penalty commitment exists yet,
        it is created by _create_payment_request_penalty_commitment().
        Returns (ok, message).
        """
        AnalyticLine = self.env["account.analytic.line"]

        for label, account, amount in self._lak_components():
            if not amount or amount <= 0:
                continue

            if not account:
                return False, f"{label} account is not configured."

            original = AnalyticLine.search([
                ("debt_schedule_id", "=", debt_schedule.id),
                ("general_account_id", "=", account.id),
                ("is_encumbrance", "=", True),
            ], order="id", limit=1)

            if not original:
                if label == "Penalty":
                    continue  # will be created from the Payment Request
                return False, (
                    f"No {label} commitment exists for Debt Schedule "
                    f"'{debt_schedule.debt_service_schedule_id}'. "
                    f"Deposit Notification has not been processed yet."
                )

            utilised = AnalyticLine.search([
                ("debt_schedule_id", "=", debt_schedule.id),
                ("general_account_id", "=", account.id),
                ("is_encumbrance", "=", True),
                ("id", "!=", original.id),
            ])

            remaining = abs(original.amount) - sum(abs(l.amount) for l in utilised)
            # other Payment Requests with a bill but no commitment reversal yet
            remaining -= self._pending_amount(debt_schedule, label)

            if remaining <= 0:
                return False, f"{label} commitment fully utilized."

            if amount > remaining:
                return False, (
                    f"{label} amount exceeds available commitment.\n"
                    f"Remaining : {remaining}\n"
                    f"Requested : {amount}"
                )

        return True, False

    def _create_payment_request_penalty_commitment(self, debt_schedule):
        """Penalty introduced at Payment Request time: create its commitment now."""
        self.ensure_one()

        if not self.penalty_amount_lak or self.penalty_amount_lak <= 0:
            return True

        if not self.penalty_account_id:
            self.write({
                "state": "error",
                "error_message": "Penalty account is required when Payment Request contains a penalty.",
            })
            return False

        AnalyticLine = self.env["account.analytic.line"]

        if AnalyticLine.search_count([
            ("debt_schedule_id", "=", debt_schedule.id),
            ("general_account_id", "=", self.penalty_account_id.id),
            ("is_encumbrance", "=", True),
        ]):
            return True

        budget = self.env["budget.budget"].search([
            ("state", "=", "approved"),
            ("date_from", "<=", self.due_date),
            ("date_to", ">=", self.due_date),
        ], limit=1)
        if not budget:
            self.write({"state": "error",
                        "error_message": "No approved budget found for Payment Request penalty."})
            return False

        budget_line = budget.budget_line_ids.filtered(
            lambda l: l.segment1 and l.segment1.is_debt
            and l.account_id and l.account_id.id == self.penalty_account_id.id
        )
        if not budget_line:
            self.write({"state": "error",
                        "error_message": "No approved budget found for Penalty Account."})
            return False
        budget_line = budget_line[0]

        penalty_amount = self.penalty_amount_lak
        if budget_line.balance < penalty_amount:
            self.write({
                "state": "error",
                "error_message": (
                    "Insufficient budget for Penalty.\n"
                    f"Available : {budget_line.balance}\n"
                    f"Required : {penalty_amount}"
                ),
            })
            return False

        debt_bill_type = self.env["bill.type"].search(
            [("bill_type", "=", "debt_repayment")], limit=1)
        
        line_vals = {
            "name": f"Penalty Commitment - {self.debt_service_schedule_id}",
            "general_account_id": self.penalty_account_id.id,
            "date": self.due_date,
            "amount": abs(penalty_amount),   # commitment is POSITIVE
            "ref": self.debt_service_schedule_id,
            "is_encumbrance": True,
            "debt_line_type": "commitment",
            "debt_schedule_id": debt_schedule.id,
            "bill_type_id": debt_bill_type.id if debt_bill_type else False,
            "original_currency_id": self.currency_id.id,
            "original_amount": abs(self.penalty_amount),
        }
        line_vals.update(debt_schedule._dimension_vals(budget_line))
        line = AnalyticLine.create(line_vals)
        debt_schedule.write({"analytic_line_ids": [(4, line.id)]})
        return True

    # ------------------------------------------------------------------
    # STEP 3: CREATE VENDOR BILL
    # ------------------------------------------------------------------

    def action_create_vendor_bill(self):
        self.ensure_one()

        if self.vendor_bill_id:
            return self.vendor_bill_id

        existing_bill = self.env['account.move'].search([
            ('payment_request_id', '=', self.id),
            ('move_type', '=', 'in_invoice'),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing_bill:
            self.write({'vendor_bill_id': existing_bill.id, 'state': 'processed',
                        'error_message': False})
            return existing_bill

        # --- Debt Schedule (must be processed) ---
        schedule = self.env['debt.commitment.schedule'].search([
            ('debt_service_schedule_id', '=', self.debt_service_schedule_id),
            ('state', '=', 'processed'),
        ], limit=1)
        if not schedule:
            self.write({
                'state': 'error',
                'error_message': "Debt Schedule '%s' not found/Processed." % self.debt_service_schedule_id,
            })
            return False
    
        # --- Lender / partner (CHANGED 1: reuse what validation already resolved) ---
        partner = self.partner_id
        if not partner:
            partner, bank, err = self._resolve_creditor_bank()
            if err:
                self.write({"state": "error", "error_message": err})
                return False
            self.write({"partner_id": partner.id, "partner_bank_id": bank.id})

        # --- Commitment must exist & have balance ---
        success, message = self._validate_commitment(schedule)
        if not success:
            self.write({"state": "error", "error_message": message})
            return False

        # --- Penalty commitment (only when introduced by the Payment Request) ---
        if not self._create_payment_request_penalty_commitment(schedule):
            return False

        
        lender = self.env['debt.commitment.lender.granter'].search(
            [('partner_id', '=', partner.id)], limit=1)

        # --- Product ---
        product = self.env['product.product'].search([('default_code', '=', 'DEBT_REPAYMENT')], limit=1)
        if not product:
            product = self.env['product.product'].create({
                'name': 'Description',
                'default_code': 'DEBT_REPAYMENT',
                'type': 'service',
                'purchase_ok': True,
                'sale_ok': False,
            })

        # --- Dimensions from the schedule commitment ---
        # CHANGED 2: use the bank account linked at validation first
        partner_bank = self.partner_bank_id or (partner.bank_ids[:1] if partner.bank_ids else False)

        enc = schedule.analytic_line_ids[:1]
        organisation = enc.x_plan2_id.id if enc and enc.x_plan2_id else False
        program = enc.x_plan4_id.id if enc and enc.x_plan4_id else False
        geo_location = enc.x_plan5_id.id if enc and enc.x_plan5_id else False
        source_of_fund = schedule.segment2.id if schedule.segment2 else False
        project = schedule.segment4.id if schedule.segment4 else False

        bill_type = self.env['bill.type'].search([('bill_type', '=', 'debt_repayment')], limit=1)

        # --- Lines ---
        invoice_lines = []
        originals = {
            "Principal": self.principal_amount,
            "Interest": self.interest_amount,
            "Penalty": self.penalty_amount,
        }
        for label, account, amount in self._lak_components():
            if not amount or not account:
                continue
            invoice_lines.append((0, 0, {
                "product_id": product.id,
                "name": f"{label} - {self.debt_service_schedule_id}",
                "quantity": 1,
                "price_unit": amount,
                "debt_account_id": account.id,
                "tax_ids": [(6, 0, [])],
                "original_currency_id": self.currency_id.id if self.currency_id else False,
                "original_currency_amount": originals[label] or 0.0,
            }))

        bank_name = bank_code = bank_acc = False
        if partner_bank:
            bank_name = partner_bank.bank_id.name if partner_bank.bank_id else False
            bank_code = partner_bank.bank_id.bic if partner_bank.bank_id else False
            bank_acc = partner_bank.acc_number
        if lender:
            bank_name = bank_name or lender.bank_name
            bank_code = bank_code or lender.bank_swift_code
            bank_acc = bank_acc or lender.bank_account_number

        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': partner.id,
            'partner_bank_id': partner_bank.id if partner_bank else False,  # CHANGED 3
            'invoice_date': self.due_date,
            'invoice_origin': self.debt_service_schedule_id,
            'payment_request_id': self.id,
            'debt_schedule_id': schedule.id,
            'ref': self.debt_service_schedule_id,
            'invoice_date_due': self.due_date,
            'bill_type_id': bill_type.id if bill_type else False,
            'is_debt': True,
            'loan_reference_number': self.loan_reference_number,
            'debt_detail_id': self.debt_detail_id.id or schedule.debt_detail_id.id or False,
            'loan_type': self.loan_type,
            'bank_name': bank_name,
            'bank_code': bank_code,
            'bank_account_number': bank_acc,
            'segment1': organisation,
            'segment2': source_of_fund,
            'segment3': geo_location,
            'segment4': project,
            'segment5': program,
            'invoice_line_ids': invoice_lines,
        })

        self.write({'vendor_bill_id': bill.id, 'state': 'processed', 'error_message': False})
        self._request_bill_approval(bill)
        self._create_finance_advisor_activity(bill)
        return bill


    def _request_bill_approval(self, bill):
        """Send the vendor bill for approval (draft -> pending approval)."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                bill.request_validation()
        except Exception as e:
            _logger.exception("Request validation failed for bill %s", bill.id)
            self.write({'error_message': _("Bill created but approval request failed: %s") % e})
    
    def _create_finance_advisor_activity(self, bill):
        self.ensure_one()

        advisor_id = self.env["ir.config_parameter"].sudo().get_param(
            "tbip_integration.finance_advisor_user_id")
        if not advisor_id:
            return

        advisor = self.env["res.users"].browse(int(advisor_id))
        if not advisor.exists():
            return

        bill.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=advisor.id,
            summary=_("Vendor Bill Approval Required"),
            note=_(
                """
                Vendor Bill: %s
                Partner: %s
                Amount: %s

                This vendor bill was automatically generated from a Payment Request.
                Please review and approve.
                """
            ) % (
                bill.name or "",
                bill.partner_id.name or "",
                bill.currency_id.symbol and f"{bill.currency_id.symbol} {bill.amount_total}"
                or bill.amount_total,
            ),
        )

    # ------------------------------------------------------------------
    # STEP 4-6: BILL LIFECYCLE
    #   bill posted -> reverse commitment + create obligation
    #   bill paid   -> reverse obligation
    # Driven by the cron, so it works whatever approval flow posts the bill.
    # ------------------------------------------------------------------

    def _lifecycle_done(self, line_type):
        self.ensure_one()
        return self.env["account.analytic.line"].search_count([
            ("debt_payment_request_id", "=", self.id),
            ("debt_line_type", "=", line_type),
        ]) > 0

    def _create_debt_lines(self, line_type, sign, is_encumbrance, is_obligation, date):
        """
        Create one analytic line per component (principal/interest/penalty).
        Dimensions are copied from the ORIGINAL commitment line of that account,
        so budget consumption always hits the same budget line.
        sign = +1 (obligation) or -1 (reversals).

        Existing boolean fields on account.analytic.line:
          is_encumbrance = COMMITMENT lines (and their reversals)
          is_commitment  = OBLIGATION lines (and their reversals)
        The is_obligation argument below is written to is_commitment.
        """
        self.ensure_one()
        AnalyticLine = self.env["account.analytic.line"]

        schedule = self.debt_schedule_id or self.env['debt.commitment.schedule'].search(
            [('debt_service_schedule_id', '=', self.debt_service_schedule_id)], limit=1)
        if not schedule:
            raise UserError(_("Debt Schedule '%s' not found.") % self.debt_service_schedule_id)

        bill_type = self.env["bill.type"].search(
            [("bill_type", "=", "debt_repayment")], limit=1)

        labels = {
            'commitment_reversal': _("Commitment Reversal"),
            'obligation': _("Obligation"),
            'obligation_reversal': _("Obligation Reversal"),
        }

        originals = {
            "Principal": self.principal_amount,
            "Interest": self.interest_amount,
            "Penalty": self.penalty_amount,
        }

        for label, account, amount in self._lak_components():
            if not amount or amount <= 0 or not account:
                continue

            original = AnalyticLine.search([
                ("debt_schedule_id", "=", schedule.id),
                ("general_account_id", "=", account.id),
                ("is_encumbrance", "=", True),
                ("debt_line_type", "in", [False, "commitment"]),
            ], order="id", limit=1)
            if not original:
                raise UserError(_("No %s commitment found to base the %s on.") % (
                    label, labels[line_type]))

            AnalyticLine.create({
                "name": f"{label} {labels[line_type]} - {self.payment_request_id}",
                "general_account_id": account.id,
                "x_plan2_id": original.x_plan2_id.id if original.x_plan2_id else False,
                "x_plan3_id": original.x_plan3_id.id if original.x_plan3_id else False,
                "x_plan4_id": original.x_plan4_id.id if original.x_plan4_id else False,
                "x_plan5_id": original.x_plan5_id.id if original.x_plan5_id else False,
                "x_plan6_id": original.x_plan6_id.id if original.x_plan6_id else False,
                "account_id": original.account_id.id if original.account_id else False,
                "date": date,
                "amount": sign * abs(amount),
                "ref": self.debt_service_schedule_id,
                "is_encumbrance": is_encumbrance,
                "is_commitment": is_obligation,   # existing field: is_commitment = OBLIGATION
                "debt_line_type": line_type,
                "debt_schedule_id": schedule.id,
                "debt_payment_request_id": self.id,
                "bill_type_id": bill_type.id if bill_type else False,
                "original_currency_id": self.currency_id.id,
                "original_amount": sign * abs(originals[label]),
            })

    def action_sync_bill_lifecycle(self):
        """Idempotent: safe to call every cron run."""
        for rec in self:
            bill = rec.vendor_bill_id
            if not bill or bill.state != 'posted':
                continue

            today = fields.Date.today()

            # Bill approved/posted -> reverse commitment, create obligation
            if not rec._lifecycle_done('commitment_reversal'):
                rec._create_debt_lines('commitment_reversal', -1, True, False, bill.date or today)

            if not rec._lifecycle_done('obligation'):
                rec._create_debt_lines('obligation', 1, False, True, bill.date or today)

            # Bill paid -> reverse obligation
            # 'in_payment' = payment posted but not yet bank-reconciled.
            # Remove it from the list if you only want fully reconciled ('paid').
            if bill.payment_state in ('paid', 'in_payment') \
                    and not rec._lifecycle_done('obligation_reversal'):
                rec._create_debt_lines('obligation_reversal', -1, False, True, today)

            rec.error_message = False

    # ------------------------------------------------------------------
    # Import / template
    # ------------------------------------------------------------------

    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Payment Request",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "debt.commitment.payment.request",
                "default_upload_type": "payment_request",
            },
        }

    def action_download_template(self):
        try:
            from openpyxl import Workbook
        except ImportError:
            raise ValidationError(_("openpyxl library is required."))

        wb = Workbook()
        ws = wb.active
        ws.title = "Payment Request Import"

        headers = [
            "Schedule ID", "Contract ID", "Due Date", "Creditor Name", "Creditor Country",
            "Creditor Address", "Beneficiary Bank Name", "Beneficiary Branch",
            "Beneficiary SWIFT", "Beneficiary Account No", "Beneficiary IBAN", "Currency",
            "Principal Amount", "Interest Amount", "Penalty Amount", "Total Amount",
            "Principal Account Code", "Interest Account Code", "Penalty Account Code",
            "Timestamp", "Import Status",
        ]
        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2
        for rec in self.search([]):
            values = [
                rec.debt_service_schedule_id or "",
                rec.loan_reference_number or "",
                rec.due_date or "",
                rec.lender_name or "",
                rec.lender_country or "",
                rec.lender_address or "",
                rec.lender_bank_name or "",
                rec.lender_bank_branch or "",
                rec.lender_bank_swift_code or "",
                rec.lender_bank_account_number or "",
                rec.lender_bank_iban_number or "",
                rec.currency or "",
                rec.principal_amount or 0,
                rec.interest_amount or 0,
                rec.penalty_amount or 0,
                rec.total_amount or 0,
                rec.principal_account_id.code or "",
                rec.interest_account_id.code or "",
                rec.penalty_account_id.code or "",
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S") if rec.timestamp else "",
                "",
            ]
            for col, value in enumerate(values, start=1):
                ws.cell(row=row, column=col).value = value
            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Payment_Request_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }
    

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        for rec in self:
            p = rec.partner_id
            if not p:
                continue

            rec.lender_name = p.name
            rec.lender_country = p.country_id.name if p.country_id else False

            address_parts = [p.street, p.street2, p.city, p.zip]
            rec.lender_address = ", ".join(part for part in address_parts if part) or False

            # Default to the partner's first bank account; the user can change it
            rec.partner_bank_id = p.bank_ids[:1]
            rec._fill_bank_fields_from_partner_bank()

    @api.onchange('partner_bank_id')
    def _onchange_partner_bank_id(self):
        for rec in self:
            rec._fill_bank_fields_from_partner_bank()

    def _fill_bank_fields_from_partner_bank(self):
        """Copy the selected res.partner.bank into the lender_bank_* char fields."""
        self.ensure_one()
        bank = self.partner_bank_id
        if not bank:
            self.lender_bank_name = False
            self.lender_bank_swift_code = False
            self.lender_bank_account_number = False
            self.lender_bank_iban_number = False
            return

        self.lender_bank_name = bank.bank_id.name if bank.bank_id else False
        self.lender_bank_swift_code = bank.bank_id.bic if bank.bank_id else False
        self.lender_bank_account_number = bank.acc_number
        self.lender_bank_iban_number = bank.sanitized_acc_number