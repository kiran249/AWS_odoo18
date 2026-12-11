from odoo import models, fields, api, _
import base64
import io

from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval

from odoo.exceptions import UserError, ValidationError


class DebtCommitmentSchedule(models.Model):
    _name = 'debt.commitment.schedule'
    _description = 'Debt Schedule'
    _rec_name = "debt_service_schedule_id"
    _table = "debt_schedule_staging"

    _inherit = ['mail.thread', 'mail.activity.mixin', 'debt.commitment.summary.mixin']

    debt_service_schedule_id = fields.Char(required=True, string="Schedule ID", tracking=True)
    loan_reference_number = fields.Char(required=True, string="Contract ID", tracking=True)
    due_date = fields.Date()
    expected_repayment_date = fields.Date()
    currency = fields.Char(string="Account Currency", tracking=True)

    due_principal_amount = fields.Monetary(currency_field="currency_id", tracking=True)
    due_interest_amount = fields.Monetary(currency_field="currency_id", tracking=True)
    due_penalty_amount = fields.Monetary(currency_field="currency_id", tracking=True)

    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        required=True, tracking=True,
    )
    currency_id = fields.Many2one('res.currency', string="Currency", tracking=True)
    company_currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id,
        tracking=True,
    )

    timestamp = fields.Datetime(string="Timestamp", related="create_date", store=True, readonly=True)

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Selected for Processing'),
        ('processed', 'Processed'),
        ('error', 'Error'),
    ], default='draft', tracking=True)

    error_message = fields.Text(tracking=True)
    correlation_id = fields.Char(tracking=True)
    audit_log_id = fields.Many2one('audit.log.entry')

    payment_request_ids = fields.One2many(
        'debt.commitment.payment.request', 'debt_schedule_id', tracking=True)

    principal_account_id = fields.Many2one("account.account", string="Principal Account", tracking=True)
    penalty_account_id = fields.Many2one('account.account', string="Penalty Account", tracking=True)
    interest_account_id = fields.Many2one('account.account', string="Interest Account", tracking=True)

    analytic_line_id = fields.Many2one('account.analytic.line', string="Encumbrance Entry")
    analytic_line_ids = fields.Many2many('account.analytic.line', string='Encumbrance Lines')

    exchange_rate = fields.Float(string="Exchange Rate")
    principal_amount_lak = fields.Monetary(string="Principal Amount", currency_field="company_currency_id", tracking=True)
    interest_amount_lak = fields.Monetary(string="Interest Amount", currency_field="company_currency_id", tracking=True)
    penalty_amount_lak = fields.Monetary(string="Penalty Amount", currency_field="company_currency_id", tracking=True)

    encumbrance_count = fields.Integer(compute="_compute_encumbrance_count")
    payment_request_count = fields.Integer(compute="_compute_payment_request_count")
    fiscal_year = fields.Char(string="Fiscal Year", compute="_compute_fiscal_year", store=True)

    loan_start_date = fields.Date(string="Loan Start Date", tracking=True)
    loan_end_date = fields.Date(string="Loan End Date", tracking=True)
    sanction_order_number = fields.Char(string="Sanction Order Number", tracking=True)

    loan_type = fields.Selection([
        ('opening_market_borrowing', 'Opening Market Borrowing'),
        ('negotiated_loans', 'Negotiated Loans'),
        ('investment_loan', 'Investment Loan'),
        ('subsidy_loan', 'Subsidy Loan'),
        ('term_loan', 'Term Loan'),
    ], default='opening_market_borrowing', string="Loan Type", tracking=True)

    borrowing_terms = fields.Text(string="Borrowing Terms", tracking=True)

    fund_type = fields.Selection([('other', 'Other'),], tracking=True)

    summary_log_ids = fields.One2many(
        "debt.commitment.summary.log",
        "res_id",
        string="Summary Log",
        domain=lambda self: [("res_model", "=", self._name)],
        readonly=True,
    )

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
    

    def _dimension_vals(self, budget_line=False):
        """Analytic line columns. Per segment: schedule first, budget line only if the schedule is empty."""
        self.ensure_one()
        field_map = self.env['account.analytic.line']._get_segment_field_map()
        vals = {}

        for seg, col in field_map.items():
            acc = self[seg] if seg in self._fields else False
            if not acc and budget_line and seg in budget_line._fields:
                acc = budget_line[seg]
            if acc:
                vals[col] = acc.id

        # Organisation: still needed even if neither source has it
        debt_analytic = self.segment1 if self.segment1.is_debt else \
            self.env["account.analytic.account"].search([("is_debt", "=", True)], limit=1)
        if not debt_analytic:
            raise UserError(_("No analytic account configured with Is Debt enabled."))
        vals.setdefault(debt_analytic.root_plan_id._column_name(), debt_analytic.id)
        return vals
    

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
    # Computes
    # ------------------------------------------------------------------

    @api.depends("expected_repayment_date")
    def _compute_fiscal_year(self):
        for rec in self:
            rec.fiscal_year = (
                str(rec.expected_repayment_date.year)
                if rec.expected_repayment_date else False
            )

    def _compute_encumbrance_count(self):
        for rec in self:
            rec.encumbrance_count = self.env["account.analytic.line"].search_count([
                ("debt_schedule_id", "=", rec.id),
                ("is_encumbrance", "=", True),
            ])
    
    @api.depends("payment_request_ids")
    def _compute_payment_request_count(self):
        for rec in self:
            rec.payment_request_count = len(rec.payment_request_ids)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def unlink(self):
        for rec in self:
            if rec.payment_request_ids:
                raise UserError(_(
                    "Debt Schedule '%s' cannot be deleted because "
                    "it has %s Payment Request(s) linked to it."
                ) % (rec.debt_service_schedule_id, len(rec.payment_request_ids)))

            encumbrances = self.env["account.analytic.line"].search([
                ("debt_schedule_id", "=", rec.id),
                ("is_encumbrance", "=", True),
            ])
            if encumbrances:
                encumbrances.unlink()

        return super().unlink()

    # ------------------------------------------------------------------
    # Buttons / import / template
    # ------------------------------------------------------------------

    def action_view_encumbrances(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Commitments",
            "res_model": "account.analytic.line",
            "view_mode": "list,form",
            "domain": [
                ("debt_schedule_id", "=", self.id),
                ("is_encumbrance", "=", True),
            ],
            "context": {"create": False},
        }
    
    def action_view_payment_requests(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Loan Repayment Bill",
            "res_model": "debt.commitment.payment.request",
            "view_mode": "list,form",
            "domain": [("debt_schedule_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Debt Schedule",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "debt.commitment.schedule",
                "default_upload_type": "schedule",
            },
        }

    def action_download_template(self):
        try:
            from openpyxl import Workbook
        except ImportError:
            raise ValidationError(_(
                'openpyxl library is required. Install it with: pip install openpyxl'))

        wb = Workbook()
        ws = wb.active
        ws.title = "Debt Schedule Import"

        headers = [
            "Debt Schedule ID", "Loan Reference Number", "Due Date",
            "Expected Repayment Date", "Currency", "Due Principal Amount",
            "Due Interest Amount", "Due Penalty Amount", "Principal Account Code",
            "Interest Account Code", "Penalty Account Code", "Timestamp", "Import Status",
        ]
        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2
        for rec in self.search([]):
            ws.cell(row=row, column=1).value = rec.debt_service_schedule_id or ""
            ws.cell(row=row, column=2).value = rec.loan_reference_number or ""
            ws.cell(row=row, column=3).value = rec.due_date or ""
            ws.cell(row=row, column=4).value = rec.expected_repayment_date or ""
            ws.cell(row=row, column=5).value = rec.currency or ""
            ws.cell(row=row, column=6).value = rec.due_principal_amount or 0
            ws.cell(row=row, column=7).value = rec.due_interest_amount or 0
            ws.cell(row=row, column=8).value = rec.due_penalty_amount or 0
            ws.cell(row=row, column=9).value = rec.principal_account_id.code or ""
            ws.cell(row=row, column=10).value = rec.interest_account_id.code or ""
            ws.cell(row=row, column=11).value = rec.penalty_account_id.code or ""
            ws.cell(row=row, column=12).value = (
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S") if rec.timestamp else "")
            ws.cell(row=row, column=13).value = ""
            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Debt_Schedule_Import.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    # ------------------------------------------------------------------
    # LAK conversion
    # ------------------------------------------------------------------

    def _prepare_lak_amounts(self):
        self.ensure_one()

        if not self.currency_id:
            raise ValidationError(_("Currency is missing."))

        company_currency = self.env.company.currency_id

        if self.currency_id == company_currency:
            return {
                "exchange_rate": 1.0,
                "principal_amount_lak": self.due_principal_amount,
                "interest_amount_lak": self.due_interest_amount,
                "penalty_amount_lak": self.due_penalty_amount,
            }

        rate = self.env["res.currency.rate"].search([
            ("currency_id", "=", self.currency_id.id),
            ("name", "<=", self.expected_repayment_date),
        ], order="name desc", limit=1)

        if not rate:
            raise ValidationError(_("No exchange rate found for %s on %s") % (
                self.currency, self.expected_repayment_date))

        exchange_rate = rate.inverse_company_rate

        return {
            "exchange_rate": exchange_rate,
            "principal_amount_lak": self.due_principal_amount * exchange_rate,
            "interest_amount_lak": self.due_interest_amount * exchange_rate,
            "penalty_amount_lak": self.due_penalty_amount * exchange_rate,
        }

    # ------------------------------------------------------------------
    # STEP 1: VALIDATE
    # ------------------------------------------------------------------

    def action_validate(self):
        for rec in self:
            errors = []

            if not rec.debt_service_schedule_id:
                errors.append("Schedule ID is required")
            else:
                duplicate = self.search([
                    ('id', '!=', rec.id),
                    ('debt_service_schedule_id', '=', rec.debt_service_schedule_id),
                    ('state', 'in', ['validated', 'processed']),
                ], limit=1)
                if duplicate:
                    errors.append(
                        "Schedule ID '%s' already exists" % rec.debt_service_schedule_id)
            if not rec.loan_reference_number:
                errors.append("Loan Reference Number is required")
            if not rec.due_date:
                errors.append("Due Date is required")
            if not rec.expected_repayment_date:
                errors.append("Expected Repayment Date is required")
            if not rec.principal_account_id:
                errors.append("Principal Account is required")
            if not rec.interest_account_id:
                errors.append("Interest Account is required")

            # Penalty is optional in Debt Schedule (may come later in Payment Request)
            if rec.due_penalty_amount and rec.due_penalty_amount > 0:
                if not rec.penalty_account_id:
                    errors.append(
                        "Penalty Account is required when Debt Schedule contains a penalty amount")

            # Currency validation
            if not rec.currency_id:
                if not rec.currency:
                    errors.append("Currency is required")
                else:
                    currency = self.env["res.currency"].search(
                        [("name", "=", rec.currency.strip())], limit=1)
                    if not currency:
                        errors.append(f"Currency '{rec.currency}' does not exist")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.currency}' is inactive")
                    else:
                        rec.currency_id = currency.id

            if rec.due_principal_amount < 0:
                errors.append("Principal Amount cannot be negative")
            if rec.due_interest_amount < 0:
                errors.append("Interest Amount cannot be negative")
            if rec.due_penalty_amount < 0:
                errors.append("Penalty Amount cannot be negative")

            if not errors:
                try:
                    rec.write(rec._prepare_lak_amounts())
                except Exception as e:
                    errors.append(str(e))

            if errors:
                rec.write({'state': 'error', 'error_message': '\n'.join(errors)})
            else:
                rec.write({'state': 'validated', 'error_message': False})

    # ------------------------------------------------------------------
    # STEP 2: PROCESS  (NO commitment here any more)
    # ------------------------------------------------------------------

    def action_process(self):
        for rec in self:
            rec.write({'state': 'processed', 'error_message': False})
        return True

    # ------------------------------------------------------------------
    # LATE SCHEDULE: loan already funded before this schedule arrived
    # ------------------------------------------------------------------

    def _has_processed_deposit(self):
        """True if a processed LOAN deposit exists for this schedule's contract."""
        self.ensure_one()
        return self.env['debt.commitment.deposit.notification'].search_count([
            ('source_reference_number', '=', self.loan_reference_number),
            ('disbursement_source', '=', 'LOAN'),
            ('state', '=', 'processed'),
        ]) > 0

    def action_commit_if_funded(self):
        """
        Called by the cron for processed schedules that have no commitment.
        If the loan already has a processed deposit, the commitment is created
        now, so the result is the same whichever record arrived first.
        The schedule state is never changed; a failure (e.g. insufficient
        budget) is shown in error_message and retried on the next run.
        """
        self.ensure_one()

        if not self._has_processed_deposit():
            return False

        had_commitment = bool(self.encumbrance_count)
        ok, message = self.action_create_commitment()

        if not ok:
            self.write({'error_message': message})
            return False

        self.invalidate_recordset(['encumbrance_count'])
        if not had_commitment and self.encumbrance_count:
            self.message_post(body=_(
                "Commitment created automatically: the loan already had a "
                "processed Deposit Notification when this schedule was processed."))
        if self.error_message:
            self.write({'error_message': False})
        return True

    # ------------------------------------------------------------------
    # COMMITMENT  (called from Deposit Notification, NOT from the cron)
    # ------------------------------------------------------------------

    def _commitment_components(self):
        self.ensure_one()
        return [
            (self.principal_account_id, self.principal_amount_lak, "Principal"),
            (self.interest_account_id, self.interest_amount_lak, "Interest"),
            (self.penalty_account_id, self.penalty_amount_lak, "Penalty"),
        ]

    def action_create_commitment(self):
        """
        Create the encumbrance (commitment) lines for this schedule.

        Returns (ok, message).
        - Idempotent: if commitment already exists -> (True, False)
        - Does NOT change the schedule state. The schedule stays 'processed';
          the caller (Deposit Notification) decides what to do with failures.
        """
        self.ensure_one()
        Analytic = self.env["account.analytic.line"]

        if Analytic.search_count([
            ("debt_schedule_id", "=", self.id),
            ("is_encumbrance", "=", True),
        ]):
            return True, False

        valid, budget_result = self._check_budget_for_schedule()
        if not valid:
            return False, budget_result

        budget = budget_result or False  # False -> future year without budget

        try:
            with self.env.cr.savepoint():
                lines = Analytic
                for account, amount, label in self._commitment_components():
                    line = self._create_encumbrance(budget, amount, account, label)
                    if line:
                        lines |= line
                self.write({"analytic_line_ids": [(6, 0, lines.ids)]})
        except Exception as e:
            return False, str(e)

        return True, False

    def _create_encumbrance(self, budget, amount, account, description):
        """Returns the created analytic line, or None if nothing to create.
        Raises UserError on configuration problems."""
        self.ensure_one()

        if not amount or amount <= 0:
            return None

        if not account:
            raise UserError(_("%s Account is not configured.") % description)

        debt_analytic = self.env["account.analytic.account"].search(
            [("is_debt", "=", True)], limit=1)
        if not debt_analytic:
            raise UserError(_("No analytic account configured with Is Debt enabled."))

        vals = {
            "name": f"{description} Commitment - {self.debt_service_schedule_id}",
            "general_account_id": account.id,
            "x_plan2_id": debt_analytic.id,
            "date": self.expected_repayment_date,
            "amount": abs(amount),
            "ref": self.debt_service_schedule_id,
            "is_encumbrance": True,
            "debt_line_type": "commitment",
            "debt_schedule_id": self.id,
            "original_currency_id": self.currency_id.id,
            "original_amount": abs(self._original_amount(description)),
        }

        debt_bill_type = self.env["bill.type"].search(
            [("bill_type", "=", "debt_repayment")], limit=1)
        if debt_bill_type:
            vals["bill_type_id"] = debt_bill_type.id

        # Copy optional dimensions from the matching budget line (if any).
        # For a FUTURE year there may legitimately be no matching line.
        budget_line = False
        if budget:
            budget_lines = budget.budget_line_ids.filtered(
                lambda l: l.segment1 and l.segment1.is_debt
                and l.account_id and l.account_id.id == account.id
            )
            if budget_lines:
                sufficient = budget_lines.filtered(lambda l: l.balance >= amount)
                budget_line = (sufficient[:1] or budget_lines[:1])[0]
                #vals.update({
                #    "account_id": budget_line.segment4.id if budget_line.segment4 else False,
                #    "x_plan3_id": budget_line.segment6.id if budget_line.segment6 else False,
                #    "x_plan4_id": budget_line.segment5.id if budget_line.segment5 else False,
                #    "x_plan5_id": budget_line.segment3.id if budget_line.segment3 else False,
                #    "x_plan6_id": budget_line.segment2.id if budget_line.segment2 else False,
                #})
        # Source of Fund and Project come from the loan master, not from the budget line
        vals["x_plan6_id"] = self.segment2.id if self.segment2 else False
        vals["account_id"] = self.segment4.id if self.segment4 else False
        vals.update(self._dimension_vals(budget_line))

        return self.env["account.analytic.line"].create(vals)

    # ------------------------------------------------------------------
    # BUDGET CHECK
    # ------------------------------------------------------------------

    def _check_budget_for_schedule(self):
        """
        Returns (True, budget) or (False, error_message).

        CURRENT YEAR: approved budget + matching debt line + sufficient balance mandatory.
        FUTURE YEAR : no budget -> allowed; budget but no matching line -> allowed;
                      matching line but insufficient balance -> rejected.
        """
        self.ensure_one()

        if not self.expected_repayment_date:
            return False, _("Expected Repayment Date is required.")

        is_future_year = self.expected_repayment_date.year > fields.Date.today().year

        budget = self.env["budget.budget"].search([
            ("state", "=", "approved"),
            ("date_from", "<=", self.expected_repayment_date),
            ("date_to", ">=", self.expected_repayment_date),
        ], limit=1)

        if not is_future_year and not budget:
            return False, _("No approved budget found.")

        if is_future_year and not budget:
            return True, False

        for account, amount, description in self._commitment_components():
            if not amount or amount <= 0:
                continue

            if not account:
                return False, _("%s Account is not configured.") % description

            budget_lines = budget.budget_line_ids.filtered(
                lambda l: l.segment1 and l.segment1.is_debt
                and l.account_id and l.account_id.id == account.id
            )

            if not budget_lines:
                if is_future_year:
                    continue
                return False, _("No approved budget line found for %s Account %s.") % (
                    description, account.code)

            if not budget_lines.filtered(lambda l: l.balance >= amount):
                available = max(budget_lines.mapped("balance") or [0.0])
                return False, _(
                    "Insufficient budget for %s. Available: %.2f, Required: %.2f."
                ) % (description, available, amount)

        return True, budget
    

    def _original_amount(self, label):
        self.ensure_one()
        return {
            "Principal": self.due_principal_amount,
            "Interest": self.due_interest_amount,
            "Penalty": self.due_penalty_amount,
        }[label]

    @api.model_create_multi
    def create(self, vals_list):
        Details = self.env['debt.details']
        Currency = self.env['res.currency']

        for vals in vals_list:
            ref = (vals.get('loan_reference_number') or '').strip()
            if ref and not vals.get('debt_detail_id'):
                # Get currency from the schedule
                currency_id = vals.get('currency_id')
                if not currency_id and vals.get('currency'):
                    currency = Currency.search([('name', '=', vals['currency'].strip().upper())], limit=1)
                    if currency:
                        currency_id = currency.id
                        vals['currency_id'] = currency_id

                # Pass currency to Loan Master
                detail_vals = {}

                if currency_id:
                    detail_vals['currency_id'] = currency_id

                debt_detail = Details._get_or_create_from_ref(ref,vals=detail_vals)

                # Update currency if existing Loan Master has no currency
                if currency_id and not debt_detail.currency_id:
                    debt_detail.write({
                        'currency_id': currency_id
                    })

                vals['debt_detail_id'] = debt_detail.id

        return super().create(vals_list)

    def write(self, vals):
        if vals.get('loan_reference_number') and 'debt_detail_id' not in vals:
            ref = vals['loan_reference_number'].strip()
            vals['debt_detail_id'] = self.env['debt.details']._get_or_create_from_ref(ref).id
        return super().write(vals)
    

    @api.onchange('debt_detail_id')
    def _onchange_debt_detail_id(self):
        if self.debt_detail_id:
            self.loan_reference_number = self.debt_detail_id.name
            self.currency_id = self.currency_id.id