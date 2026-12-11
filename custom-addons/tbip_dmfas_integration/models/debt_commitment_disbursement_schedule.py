from odoo import models, fields,api, _
import io
import base64
from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval
from odoo.exceptions import ValidationError


class DebtCommitmentDisbursementSchedul(models.Model):
    _name = 'debt.commitment.disbursement.schedule'
    _description = 'Disbursement Schedule'
    _rec_name = 'disbursement_ref_number'
    _table = 'disbursement_schedule_staging'

    _inherit = ['mail.thread', 'mail.activity.mixin', 'debt.commitment.summary.mixin']

    disbursement_source = fields.Selection([
        ('LOAN', 'Loan'),
        ('GRANT', 'Grant'),
    ], string="Source Type")

    source_reference_number = fields.Char(string="Source Ref No")
    disbursement_ref_number = fields.Char(string="Disbursement ID")
    disbursement_sequence = fields.Integer(string="Disbursement Seq")
    disbursement_year = fields.Char(string="Disbursement Year")
    disbursement_month = fields.Char(string="Disbursement Month")
    disbursement_currency = fields.Char()
    currency_id = fields.Many2one('res.currency')
    disbursement_amount = fields.Monetary(currency_field="currency_id")

    time_stamp = fields.Datetime(string="Timestamp", related="create_date", store=True, readonly=True)

    account_id = fields.Many2one("account.account", string="Account", context={'show_parent_account': True})

    state = fields.Selection([
        ('draft', 'New'),
        ('validated', 'Selected for Processing'),
        ('processed', 'Processed'),
        ('error', 'Error'),
    ], default='draft', tracking=True)

    error_message = fields.Text()

    deposit_notification_ids = fields.One2many(
        'debt.commitment.deposit.notification', 'disbursement_schedule_id',
        string='Deposit Notifications')
    deposit_notification_count = fields.Integer(compute='_compute_deposit_notification_count')

    exchange_rate = fields.Float(string="Exchange Rate")
    company_currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id)
    disbursement_amount_lak = fields.Monetary(
        string="Converted Amount", currency_field="company_currency_id")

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
    

    # ------------------------------------------------------------------

    def _prepare_lak_amount(self):
        """Convert imported disbursement amount into LAK using res.currency.rate."""
        self.ensure_one()

        if not self.currency_id:
            raise ValidationError(_("Currency is missing."))

        if self.currency_id == self.env.company.currency_id:
            self.exchange_rate = 1.0
            self.disbursement_amount_lak = self.disbursement_amount
            return

        rate = self.env["res.currency.rate"].search([
            ("currency_id", "=", self.currency_id.id),
            ("name", "<=", fields.Date.today()),
        ], order="name desc", limit=1)

        if not rate:
            raise ValidationError(
                _("No exchange rate found for %s") % self.disbursement_currency)

        lak_rate = rate.inverse_company_rate
        self.exchange_rate = lak_rate
        self.disbursement_amount_lak = self.disbursement_amount * lak_rate

    def _compute_deposit_notification_count(self):
        for rec in self:
            rec.deposit_notification_count = len(rec.deposit_notification_ids)

    def action_view_deposit_notifications(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Deposit Notifications',
            'res_model': 'debt.commitment.deposit.notification',
            'view_mode': 'list,form',
            'domain': [('disbursement_schedule_id', '=', self.id)],
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # STEP 1: VALIDATE
    # ------------------------------------------------------------------

    def action_validate(self):
        for rec in self:
            errors = []

            if not rec.disbursement_source:
                errors.append("Disbursement Source is required")
            elif rec.disbursement_source not in ['LOAN', 'GRANT']:
                errors.append("Disbursement Source must be LOAN or GRANT")

            if not rec.source_reference_number:
                errors.append("Source Reference Number required")
            if not rec.disbursement_ref_number:
                errors.append("Disbursement Reference Number required")

            # Deposit Notification links by (source ref + sequence): must be unique
            if rec.source_reference_number and rec.disbursement_sequence:
                duplicate = self.search([
                    ('id', '!=', rec.id),
                    ('source_reference_number', '=', rec.source_reference_number),
                    ('disbursement_sequence', '=', rec.disbursement_sequence),
                    ('state', 'in', ['validated', 'processed']),
                ], limit=1)
                if duplicate:
                    errors.append(
                        "Disbursement Seq %s already exists for Source Ref '%s'" % (
                            rec.disbursement_sequence, rec.source_reference_number))

            if not rec.account_id:
                errors.append("Account is required")
            if rec.disbursement_amount <= 0:
                errors.append("Amount must be greater than zero")

            if not rec.currency_id:
                if not rec.disbursement_currency:
                    errors.append("Currency is required")
                else:
                    currency = self.env["res.currency"].search(
                        [("name", "=", rec.disbursement_currency.strip())], limit=1)
                    if not currency:
                        errors.append(f"Currency '{rec.disbursement_currency}' does not exist")
                    elif not currency.active:
                        errors.append(f"Currency '{rec.disbursement_currency}' is inactive")
                    else:
                        rec.currency_id = currency.id

            if not errors:
                try:
                    rec._prepare_lak_amount()
                except Exception as e:
                    errors.append(str(e))

            if errors:
                rec.write({'state': 'error', 'error_message': '\n'.join(errors)})
            else:
                rec.write({'state': 'validated', 'error_message': False})

    # ------------------------------------------------------------------
    # STEP 2: PROCESS  (no commitment)
    # ------------------------------------------------------------------

    def action_process(self):
        for rec in self:
            rec.write({'state': 'processed', 'error_message': False})
        return True

    # ------------------------------------------------------------------
    # Import / template
    # ------------------------------------------------------------------

    def action_open_import_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Import Disbursement",
            "res_model": "dmfas.upload.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model_name": "debt.commitment.disbursement.schedule",
                "default_upload_type": "disbursement",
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
        ws.title = "Disbursement Schedule Import"

        headers = [
            "Source Type", "Source Reference Number", "Disbursement Reference Number",
            "Disbursement Sequence", "Disbursement Year", "Disbursement Month",
            "Currency", "Disbursement Amount", "Account Code", "Timestamp", "Import Status",
        ]
        for col, header in enumerate(headers, start=1):
            ws.cell(row=1, column=col).value = header

        row = 2
        for rec in self.search([]):
            ws.cell(row=row, column=1).value = rec.disbursement_source or ""
            ws.cell(row=row, column=2).value = rec.source_reference_number or ""
            ws.cell(row=row, column=3).value = rec.disbursement_ref_number or ""
            ws.cell(row=row, column=4).value = rec.disbursement_sequence or ""
            ws.cell(row=row, column=5).value = rec.disbursement_year or ""
            ws.cell(row=row, column=6).value = rec.disbursement_month or ""
            ws.cell(row=row, column=7).value = rec.disbursement_currency or ""
            ws.cell(row=row, column=8).value = rec.disbursement_amount or 0
            ws.cell(row=row, column=9).value = rec.account_id.code or ""
            ws.cell(row=row, column=10).value = (
                rec.time_stamp.strftime("%Y-%m-%d %H:%M:%S") if rec.time_stamp else "")
            ws.cell(row=row, column=11).value = ""
            row += 1

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        attachment = self.env["ir.attachment"].create({
            "name": "Disbursement_Schedule_Import_Template.xlsx",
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