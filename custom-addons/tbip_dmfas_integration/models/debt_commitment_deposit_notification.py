from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import io
import base64
import re         

from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval

import logging

_logger = logging.getLogger(__name__)

class DebtCommitmentDepositNotification(models.Model):
    _name = 'debt.commitment.deposit.notification'
    _description = 'Deposit Notification'
    _rec_name = 'disbursement_ref_number'

    _inherit = ['mail.thread', 'mail.activity.mixin', 'debt.commitment.summary.mixin']

    disbursement_source = fields.Selection([
        ('LOAN', 'Loan'),
        ('GRANT', 'Grant'),
    ])
    source_reference_number = fields.Char()
    disbursement_ref_number = fields.Char()
    disbursement_seq = fields.Integer()
    deposit_bank_account = fields.Char()
    journal_id = fields.Many2one(
        "account.journal",
        string="Deposit Bank Journal",
        domain="[('type', '=', 'bank')]",
        tracking=True,
    )
    bank_deposit_reference = fields.Char()
    deposit_date = fields.Date()
    deposit_currency = fields.Char()
    currency_id = fields.Many2one('res.currency')
    deposit_amount = fields.Monetary(currency_field="currency_id")

    timestamp = fields.Datetime(string="Timestamp", related="create_date", store=True, readonly=True)

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Selected for Processing'),
        ('processed', 'Processed'),
        ('error', 'Error'),
    ], default='draft', tracking=True)

    error_message = fields.Text()

    disbursement_schedule_id = fields.Many2one(
        'debt.commitment.disbursement.schedule', string='Disbursement Schedule')

    company_currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id)
    exchange_rate = fields.Float(string="Exchange Rate")
    deposit_amount_converted = fields.Monetary(string="Converted Amount", currency_field="company_currency_id")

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
    

    def _check_loan_active(self):
        """Return an error text, or False if the loan is Active."""
        self.ensure_one()
        if self.disbursement_source != 'LOAN':
            return False
        loan = self.debt_detail_id or self.env['debt.details']._find_from_ref(
            self.source_reference_number)
        if not loan:
            return _("Loan '%s' not found in Debt Details.") % self.source_reference_number
        if not self.debt_detail_id:
            self.debt_detail_id = loan.id          # deposit arrived before the loan existed
        if loan.loan_status == 'draft':
            return _("Loan '%s' is not Active (status: %s). Activate the loan first.") % (
                loan.name, loan.loan_status or 'not set')
        return False


    def _find_bank_journal(self):
        """Returns (journal, error_message). Matches the deposit account number
        against the bank account set on the journal (account.journal.bank_account_id)."""
        self.ensure_one()
        Journal = self.env["account.journal"]

        # Same cleanup Odoo uses: remove spaces/dashes, uppercase
        sanitized = re.sub(r"\W+", "", self.deposit_bank_account or "").upper()
        if not sanitized:
            return Journal, _("Deposit Bank Account is empty")

        journals = Journal.search([
            ("type", "=", "bank"),
            ("company_id", "=", self.env.company.id),
            ("bank_account_id.sanitized_acc_number", "=", sanitized),
        ])

        if not journals:
            return Journal, _(
                "No bank journal is linked to account number '%s'. "
                "Set it on the journal's Bank Account first."
            ) % self.deposit_bank_account
        if len(journals) > 1:
            return Journal, _(
                "Multiple journals are linked to account number '%s': %s"
            ) % (self.deposit_bank_account, ", ".join(journals.mapped("name")))

        return journals, False
    
    
    def _validate_deposit_amount(self):
        self.ensure_one()

        debt = self.debt_detail_id

        if not debt:
            return "Debt Details not found."

        existing_total = sum(
            debt.deposit_ids.filtered(lambda d: d.state == 'processed' and d.id != self.id).mapped('deposit_amount'))

        new_total = existing_total + self.deposit_amount

        if new_total > debt.loan_amount:
            return (
                f"Total deposit amount ({new_total}) cannot exceed "
                f"loan amount ({debt.loan_amount})."
            )

        return False
    # ------------------------------------------------------------------
    # STEP 1: VALIDATE  (validation only, nothing else)
    # ------------------------------------------------------------------

    def action_validate(self):
        for rec in self:
            errors = []

            if not rec.disbursement_ref_number:
                errors.append("Disbursement Reference Number required")
            if not rec.source_reference_number:
                errors.append("Source Reference Number required")
            if not rec.deposit_bank_account:
                errors.append("Deposit Bank Account required")
            if not rec.deposit_date:
                errors.append("Deposit Date required")
            if rec.deposit_amount <= 0:
                errors.append("Deposit Amount must be greater than zero")

            # Same bank deposit must never create commitments twice
            if rec.bank_deposit_reference:
                duplicate = self.search([
                    ('id', '!=', rec.id),
                    ('bank_deposit_reference', '=', rec.bank_deposit_reference),
                    ('state', 'in', ['validated', 'processed']),
                ], limit=1)
                if duplicate:
                    errors.append(
                        "Bank Deposit Reference '%s' already exists" % rec.bank_deposit_reference)

            if not rec.currency_id:
                if not rec.deposit_currency:
                    errors.append("Deposit Currency is required")
                else:
                    currency = self.env["res.currency"].search(
                        [("name", "=", rec.deposit_currency.strip())], limit=1)
                    if not currency:
                        errors.append(f"Currency '{rec.deposit_currency}' does not exist")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.deposit_currency}' is inactive")
                    else:
                        rec.currency_id = currency.id

            # map the bank account number to the bank journal
            if rec.deposit_bank_account:
                journal, journal_error = rec._find_bank_journal()
                if not journal_error:
                    journal_currency = journal.bank_account_id.currency_id or journal.company_id.currency_id
                    if rec.currency_id and journal_currency != rec.currency_id:
                        journal_error = _(
                            "Journal '%s' currency (%s) does not match deposit currency (%s)"
                        ) % (journal.display_name, journal_currency.name, rec.currency_id.name)

                if journal_error:
                    rec.journal_id = False
                    errors.append(journal_error)
                    _logger.warning(
                        "Deposit Notification %s: journal mapping skipped - %s",
                        rec.disbursement_ref_number, journal_error)
                    rec.message_post(body=_("Journal mapping skipped: %s") % journal_error)
                else:
                    rec.journal_id = journal.id

            loan_error = rec._check_loan_active()
            if loan_error:
                errors.append(loan_error)

            if not errors:
                try:
                    rec._prepare_converted_amount()
                except Exception as e:
                    errors.append(str(e))

            if errors:
                rec.write({'state': 'error', 'error_message': '\n'.join(errors)})
            else:
                rec.write({'state': 'validated', 'error_message': False})

    def _prepare_converted_amount(self):
        self.ensure_one()
        if self.currency_id == self.env.company.currency_id:
            self.exchange_rate = 1.0
            self.deposit_amount_converted = self.deposit_amount
            return

        rate = self.env["res.currency.rate"].search([
            ("currency_id", "=", self.currency_id.id),
            ("name", "<=", self.deposit_date),
        ], order="name desc", limit=1)
        if not rate:
            raise ValidationError(_("No exchange rate found for %s on %s") % (
                self.deposit_currency, self.deposit_date))
        self.exchange_rate = rate.inverse_company_rate
        self.deposit_amount_converted = self.deposit_amount * rate.inverse_company_rate

    # ------------------------------------------------------------------
    # STEP 2: LINK DISBURSEMENT SCHEDULE
    # ------------------------------------------------------------------

    def _link_disbursement_schedule(self):
        """Returns the linked (processed) disbursement schedule or an empty recordset."""
        self.ensure_one()
        disbursement = self.env['debt.commitment.disbursement.schedule'].search([
            ('source_reference_number', '=', self.source_reference_number),
            ('disbursement_sequence', '=', self.disbursement_seq),
            ('state', '=', 'processed'),
        ], limit=1)
        if disbursement:
            self.disbursement_schedule_id = disbursement.id
        return disbursement

    # ------------------------------------------------------------------
    # STEP 3: FIND RELATED DEBT SCHEDULE(S) + CREATE COMMITMENT
    # ------------------------------------------------------------------

    def _create_commitments(self):
        """
        Debt Schedules are linked to the loan by loan_reference_number.
        Every PROCESSED schedule of this loan that has no commitment yet
        gets its commitment now. Already-committed schedules are skipped
        (action_create_commitment is idempotent).

        AMOUNT RULE (why the deposit amount is NOT used):
        The deposit is the TRIGGER ("the loan is really funded, so
        repayments are now a real liability"). The AMOUNT is the debt
        service due in each Debt Schedule (principal / interest / penalty,
        in LAK). Reasons:
          1. A commitment reserves budget for the FUTURE REPAYMENT, not for
             the money received. Committing the deposit (e.g. 10M) would
             over-reserve against a 2.25M repayment.
          2. The Payment Request check and the reversal after bill posting
             work per schedule and per account (principal / interest /
             penalty). Only schedule amounts can be consumed that way.
          3. Future-year schedules are already handled by the budget rules
             in _check_budget_for_schedule().
        DebtCommitmentSchedule._commitment_components() is the single
        place that decides the amounts.
        DebtCommitmentSchedule._commitment_components() is the single
        place that decides the amounts.

        Returns (ok, message).
        """
        self.ensure_one()

        # Grants have no debt schedule -> nothing to commit.
        if self.disbursement_source != 'LOAN':
            return True, False

        schedules = self.env['debt.commitment.schedule'].search([
            ('loan_reference_number', '=', self.source_reference_number),
            ('state', '=', 'processed'),
        ])

        if not schedules:
            return False, _(
                "No processed Debt Schedule found for Contract '%s'."
            ) % self.source_reference_number

        messages = []
        for schedule in schedules:
            had_commitment = bool(schedule.encumbrance_count)
            ok, msg = schedule.action_create_commitment()
            if not ok:
                messages.append(f"{schedule.debt_service_schedule_id}: {msg}")
                continue

            # Audit trail: which deposit triggered this commitment
            schedule.invalidate_recordset(['encumbrance_count'])
            if not had_commitment and schedule.encumbrance_count:
                schedule.message_post(body=_(
                    "Commitment created by Deposit Notification %s "
                    "(Bank Deposit Ref: %s)."
                ) % (self.disbursement_ref_number, self.bank_deposit_reference or "-"))

        if messages:
            return False, '\n'.join(messages)
        return True, False

    # ------------------------------------------------------------------
    # STEP 4: PROCESS
    # ------------------------------------------------------------------

    def action_process(self):
        
        for rec in self:
            loan_error = rec._check_loan_active()
            if loan_error:
                rec.write({'state': 'error', 'error_message': loan_error})
                continue
            error = rec._validate_deposit_amount()
            if error:
                rec.write({'state': 'error','error_message': error,})
                continue
            disbursement = rec._link_disbursement_schedule()
            if not disbursement:
                rec.write({
                    'state': 'error',
                    'error_message': _(
                        "No processed Disbursement Schedule found for "
                        "Source Ref '%s' / Sequence %s."
                    ) % (rec.source_reference_number, rec.disbursement_seq),
                })
                continue

            ok, message = rec._create_commitments()
            if not ok:
                rec.write({'state': 'error', 'error_message': message})
                continue

            rec.write({'state': 'processed', 'error_message': False})
            rec.debt_detail_id._update_disbursed_status() 
        return True

    # ------------------------------------------------------------------
    # Import / template
    # ------------------------------------------------------------------

    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Deposit Notification",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "debt.commitment.deposit.notification",
                "default_upload_type": "deposit",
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
        ws.title = "Deposit Notifications"

        headers = [
            "Source Type", "Source Reference Number", "Disbursement Reference Number",
            "Disbursement Sequence", "Deposit Bank Account", "Bank Deposit Reference",
            "Deposit Date", "Deposit Currency", "Deposit Amount", "Timestamp", "Import Status",
        ]
        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2
        for rec in self.search([]):
            ws.cell(row=row, column=1).value = rec.disbursement_source or ""
            ws.cell(row=row, column=2).value = rec.source_reference_number or ""
            ws.cell(row=row, column=3).value = rec.disbursement_ref_number or ""
            ws.cell(row=row, column=4).value = rec.disbursement_seq or ""
            ws.cell(row=row, column=5).value = rec.deposit_bank_account or ""
            ws.cell(row=row, column=6).value = rec.bank_deposit_reference or ""
            ws.cell(row=row, column=7).value = rec.deposit_date or ""
            ws.cell(row=row, column=8).value = rec.deposit_currency or ""
            ws.cell(row=row, column=9).value = rec.deposit_amount or 0
            ws.cell(row=row, column=10).value = (
                rec.timestamp.strftime("%Y-%m-%d %H:%M:%S") if rec.timestamp else "")
            ws.cell(row=row, column=11).value = ""
            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Deposit_Notification_Template.xlsx",
            "type": "binary",
            "datas": base64.b64encode(output.read()),
            "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }
    

    @api.model_create_multi
    def create(self, vals_list):
        Details = self.env['debt.details']
        for vals in vals_list:
            ref = (vals.get('source_reference_number') or '').strip()
            if ref and not vals.get('debt_detail_id'):
                vals['debt_detail_id'] = Details._get_or_create_from_ref(ref).id
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('source_reference_number') and 'debt_detail_id' not in vals:
            ref = vals['source_reference_number'].strip()
            vals['debt_detail_id'] = self.env['debt.details']._get_or_create_from_ref(ref).id
        return super().write(vals)
    
    @api.onchange('debt_detail_id')
    def _onchange_debt_detail_id(self):
        if self.debt_detail_id:
            self.source_reference_number = self.debt_detail_id.name