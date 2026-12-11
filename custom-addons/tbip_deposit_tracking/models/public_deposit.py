from odoo import api, fields, models, _
from lxml import etree
import json
import os
from odoo.exceptions import ValidationError,UserError

MAX_TEXT_LENGTH = 250
MAX_FILE_SIZE_MB = 128
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".xls", ".xlsx", ".csv"}

class PublicDeposit(models.Model):
    _name = "public.deposit"
    _description = "Public Deposit"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "name"
    _order = "id desc"

    name = fields.Char(
        string="Deposit Number",
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
        tracking=True,
    )

    segment1 = fields.Many2one('account.analytic.account')

    date = fields.Date(
        string="Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )

    partner_id = fields.Many2one(
        "res.partner",
        string="Depositor",
        required=True,
        tracking=True,
    )

    deposit_type_id = fields.Many2one(
        "public.deposit.type",
        string="Deposit Type",
        required=True,
    )

    description = fields.Text(string="Description")

    journal_id = fields.Many2one(
        "account.journal",
        string="Journal",
        required=True,
        domain="[('type','in',['bank','cash'])]",
    )

    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    amount = fields.Monetary(
        string=" Deposit Amount",
        currency_field="currency_id",
        required=True,
    )

    maturity_date = fields.Date(string="Maturity Date")

    terms = fields.Text(string="Terms & Conditions")

    remarks = fields.Text(string="Remarks")

    move_id = fields.Many2one(
        "account.move",
        string="Journal Entry",
        readonly=True,
        copy=False,
    )

    refund_bill_id = fields.Many2one(
        "account.move",
        string="Refund Bill",
        readonly=True,
        copy=False,
        domain="[('move_type','=','in_invoice')]",
    )

    
    
    state = fields.Selection([
        ("draft", "Draft"),
        ("pending_approval", "Pending Approval"),
        ("approved", "Approved"),
    ], default="draft", tracking=True)

    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
       
    )

    deposit_status = fields.Selection([
        ("active", "Active"),
        ("matured", "Matured"),
        ("partially_settled", "Partially Settled"),
        ("settled", "Settled"),
    ], default=False, tracking=True)

    converted_amount = fields.Monetary(
        string="Converted Amount",
        currency_field="currency_id",
        default=0.0,
        readonly=True,
        tracking=True,
    )

    remaining_amount = fields.Monetary(
        string="Remaining Amount",
        currency_field="currency_id",
        compute="_compute_remaining_amount",
        store=True,
    )

    conversion_count = fields.Integer(
        string="No. of Conversions",
        default=0,
    )

    revenue_move_ids = fields.Many2many(
        "account.move",
        "public_deposit_revenue_move_rel",
        "deposit_id",
        "move_id",
        string="Revenue Journal Entries",
        readonly=True,
    )

    refunded_amount = fields.Monetary(
        string="Refunded Amount",
        currency_field="currency_id",
        default=0.0,
        tracking=True,
        readonly=True,
    )

    attachment_ids = fields.Many2many(
        'ir.attachment',
        'public_deposit_attachment_rel',
        'deposit_id',
        'attachment_id',
        string='Supporting Documents',
    )

    refund_count = fields.Integer(string="No. of Refunds",default=0,)

    refund_bill_ids = fields.Many2many(
        "account.move",
        "public_deposit_refund_bill_rel",
        "deposit_id",
        "move_id",
        string="Refund Bills",
        readonly=True,
        )
    

    journal_entry_count = fields.Integer(compute="_compute_counts")
    revenue_journal_count = fields.Integer(compute="_compute_counts")
    refund_bill_count = fields.Integer(compute="_compute_counts")


    @api.constrains('attachment_ids')
    def _check_attachment_sizes(self):
        for record in self:
            for attachment in record.attachment_ids:
                if (attachment.file_size or 0) > MAX_FILE_SIZE_BYTES:
                    raise ValidationError(
                        _(
                            "Attachment '%(name)s' is too large (%(size).1f MB). "
                            "Maximum allowed size is %(max)s MB per file."
                        ) % {
                            'name': attachment.name,
                            'size': attachment.file_size / 1024 / 1024,
                            'max': MAX_FILE_SIZE_MB,
                        }
                    )
    
    @api.constrains('attachment_ids')
    def _check_allowed_file_types(self):
        allowed_txt = ", ".join(sorted(ALLOWED_EXTENSIONS))

        for record in self:
            for attachment in record.attachment_ids:
                ext = os.path.splitext(attachment.name or "")[1].lower()

                if ext not in ALLOWED_EXTENSIONS:
                    raise ValidationError(
                        _(
                            "Attachment '%(name)s': file type '%(ext)s' "
                            "is not allowed. Allowed types: %(allowed)s."
                        ) % {
                            'name': attachment.name,
                            'ext': ext or _("unknown"),
                            'allowed': allowed_txt,
                        }
                    )

    @api.constrains('description', 'terms', 'remarks')
    def _check_text_length(self):
        for record in self:
            for fname in ('description', 'terms', 'remarks'):
                value = record[fname] or ''
                if len(value) > MAX_TEXT_LENGTH:
                    label = record._fields[fname]._description_string(self.env)
                    raise ValidationError(
                        _(
                            "%(field)s cannot exceed %(max)s characters "
                            "(currently %(count)s)."
                        ) % {
                            'field': label,
                            'max': MAX_TEXT_LENGTH,
                            'count': len(value),
                        }
                    )

    def action_view_journal_entry(self):
        self.ensure_one()
        if not self.move_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Journal Entry"),
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }
    
    def action_view_revenue_journals(self):
        self.ensure_one()
        action = {
            "type": "ir.actions.act_window",
            "name": _("Revenue Journal Entries"),
            "res_model": "account.move",
            "domain": [("id", "in", self.revenue_move_ids.ids)],
        }

        if len(self.revenue_move_ids) == 1:
            action.update({
                "view_mode": "form",
                "res_id": self.revenue_move_ids.id,
            })
        else:
            action.update({
                "view_mode": "list,form",
            })

        return action
    
    def action_view_refund_bill(self):
        self.ensure_one()
        if not self.refund_bill_id:
            return False

        return {
            "type": "ir.actions.act_window",
            "name": _("Refund Bill"),
            "res_model": "account.move",
            "res_id": self.refund_bill_id.id,
            "view_mode": "form",
        }

    @api.depends("move_id", "revenue_move_ids", "refund_bill_ids")
    def _compute_counts(self):
        for rec in self:
            rec.journal_entry_count = 1 if rec.move_id else 0
            rec.revenue_journal_count = len(rec.revenue_move_ids)
            rec.refund_bill_count = len(rec.refund_bill_ids)

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = seq.next_by_code("public.deposit") or _("New")
        return super().create(vals_list)
    
    @api.depends("amount", "converted_amount", "refunded_amount")
    def _compute_remaining_amount(self):
        for rec in self:
            rec.remaining_amount = (
                rec.amount
                - rec.converted_amount
                - rec.refunded_amount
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
                    node.attrib.pop("invisible", None)
                    node.set("column_invisible", "1")

                    try:
                        modifiers = json.loads(node.get("modifiers") or "{}")
                    except Exception:
                        modifiers = {}

                    modifiers.pop("invisible", None)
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
    

    def write(self, vals):
        res = super().write(vals)

        if vals.get("state") == "approved":
            for record in self:
                if not record.move_id:
                    record._create_deposit_journal_entry()
                if not record.deposit_status:
                    record.deposit_status = "active"

        return res
    

   


    def _create_deposit_journal_entry(self):

        self.ensure_one()

        if not self.journal_id:
            raise ValidationError(
                _("Please select a Journal.")
            )

        if not self.deposit_type_id:
            raise ValidationError(
                _("Please select Deposit Type.")
            )


        debit_account = self.deposit_type_id.debit_account_id
        credit_account = self.deposit_type_id.credit_account_id


        if not debit_account or not credit_account:
            raise ValidationError(
                _("Please configure Debit and Credit accounts in Deposit Type.")
            )

        company = self.journal_id.company_id
        company_currency = company.currency_id
        deposit_currency = self.currency_id

        exchange_rate = deposit_currency._get_conversion_rate(
                deposit_currency,
                company_currency,
                company,
                self.date,
            )

        move_vals = {
            "move_type": "entry",
            "date": self.date,
            "treasury_type":self.journal_id.treasury_type,
            "segment1":self.segment1.id,
            "journal_id": self.journal_id.id,
            "exchange_rate": exchange_rate,
            "currency_id": deposit_currency.id,
            "amount": self.amount,
            "ref": self.name,

            "line_ids": [
                (0, 0, {
                    "account_id": debit_account.id,
                    "debit": self.amount,
                    "credit": 0.0,
                    "name": self.description or self.name,
                    "partner_id": self.partner_id.id,
                    "currency_id": deposit_currency.id,
                    "amount_currency": self.amount,
                }),

                (0, 0, {
                    "account_id": credit_account.id,
                    "debit": 0.0,
                    "credit": self.amount,
                    "name": self.description or self.name,
                    "partner_id": self.partner_id.id,
                    "currency_id": deposit_currency.id,
                    "amount_currency": -self.amount,
                }),
            ],
        }


        move = self.env["account.move"].create(move_vals)

        move.action_post()

        self.move_id = move.id



    @api.model
    def _cron_check_deposit_maturity(self):

        today = fields.Date.today()

        deposits = self.search([
            ("state", "=", "approved"),
            ("deposit_status", "=", "active"),
            ("maturity_date", "!=", False),
            ("maturity_date", "<=", today),
        ])

        for deposit in deposits:

            deposit.deposit_status = "matured"

            deposit.message_post(
                body=_(
                    "This deposit has matured. "
                    "Please choose Refund or Revenue Conversion."
                )
            )

    
    def _get_notification_partners(self):
        """Creator + every approver from the review lines, as res.partner records."""
        self.ensure_one()
        partners = self.create_uid.partner_id

        for review in self.review_ids:
            if "reviewer_id" in review._fields and review.reviewer_id:
                partners |= review.reviewer_id.partner_id

            if "reviewer_ids" in review._fields and review.reviewer_ids:
                partners |= review.reviewer_ids.mapped("partner_id")

            if "done_by" in review._fields and review.done_by:
                partners |= review.done_by.partner_id

        return partners

    def _notify_creator_and_reviewers(self, subject, body):
        """Send a chatter message + email/inbox notification to creator and reviewers."""
        self.ensure_one()
        partners = self._get_notification_partners()
        if not partners:
            return False

        self.message_post(
            subject=subject,
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            partner_ids=partners.ids,
        )
        return True

    def _convert_to_revenue(self, amount):
        self.ensure_one()

        liability = self.deposit_type_id.credit_account_id
        revenue = self.deposit_type_id.revenue_account_id

        if not liability:
            raise ValidationError(_("Please configure the Liability Account."))

        if not revenue:
            raise ValidationError(_("Please configure the Revenue Account."))
        
        revenue_journal = self.env["account.journal"].search(
            [("is_revenue_conversion_journal", "=", True)],
            limit=1,
        )

        if not revenue_journal:
            raise ValidationError(
                _("Please configure a Revenue Conversion Journal.")
            )
        company = self.journal_id.company_id
        company_currency = company.currency_id
        deposit_currency = self.currency_id

        exchange_rate = deposit_currency._get_conversion_rate(
                deposit_currency,
                company_currency,
                company,
                self.date,
            )
        move = self.env["account.move"].create({
            "move_type": "entry",
            "journal_id": revenue_journal.id,
            "treasury_type":self.journal_id.treasury_type,
            "segment1":self.segment1.id,
            "exchange_rate": exchange_rate,
            "amount": amount,
            "currency_id": deposit_currency.id,
            
            "date": fields.Date.today(),
            "ref": self.name,
            "line_ids": [
                (0, 0, {
                    "account_id": liability.id,
                    "debit": amount,
                    "credit": 0.0,
                    "partner_id": self.partner_id.id,
                    "currency_id": deposit_currency.id,
                    "amount_currency": amount,
                    "name": self.name,
                }),
                (0, 0, {
                    "account_id": revenue.id,
                    "debit": 0.0,
                    "credit": amount,
                    "partner_id": self.partner_id.id,
                    "currency_id": deposit_currency.id,
                    "amount_currency": -amount,
                    "name": self.name,
                }),
            ],
        })

        move.action_post()

        self.write({
            "converted_amount": self.converted_amount + amount,
            "conversion_count": self.conversion_count + 1,
            "revenue_move_ids": [(4, move.id)],
        })

        # Recompute remaining amount after the write
        self.invalidate_recordset(["remaining_amount"])

        self._update_deposit_status()

        # if self.remaining_amount <= 0:
        #     self.deposit_status = "fully_converted"
        # else:
        #     # Still awaiting further conversions
        #     self.deposit_status = "partially_converted"

        self._notify_creator_and_reviewers(
            subject=_("Deposit %s converted to revenue") % self.name,
            body=_(
                "Revenue conversion of %s has been posted for deposit %s. "
                "Remaining amount: %s."
            ) % (amount, self.name, self.remaining_amount),
        )



    
    def action_open_convert_revenue(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Convert Deposit to Revenue"),
            "res_model": "public.deposit.convert.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_deposit_id": self.id,
            },
        }


   
    

    def action_open_refund_wizard(self):
        self.ensure_one()

        if self.remaining_amount <= 0:
            raise ValidationError(
                _("There is no remaining amount available for refund.")
            )

        return {
            "type": "ir.actions.act_window",
            "name": _("Refund Deposit"),
            "res_model": "public.deposit.refund.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_deposit_id": self.id,
            },
        }
    
    def action_view_refund_bills(self):
        self.ensure_one()

        if not self.refund_bill_ids:
            return False

        action = {
            "type": "ir.actions.act_window",
            "name": _("Refund Bills"),
            "res_model": "account.move",
            "domain": [("id", "in", self.refund_bill_ids.ids)],
        }

        if len(self.refund_bill_ids) == 1:
            action.update({
                "view_mode": "form",
                "res_id": self.refund_bill_ids.id,
            })
        else:
            action.update({
                "view_mode": "list,form",
            })

        return action
    

    def _update_deposit_status(self):
        for rec in self:

            if rec.remaining_amount <= 0:
                rec.deposit_status = "settled"

            elif rec.converted_amount > 0 or rec.refunded_amount > 0:
                rec.deposit_status = "partially_settled"

            elif rec.maturity_date and rec.maturity_date <= fields.Date.today():
                rec.deposit_status = "matured"
    


    def _check_depositor_validity(self):
        for rec in self:
            partner = rec.partner_id

            if not partner:
                raise UserError(_("Please select a Depositor."))

            # Depositor must be approved
            if partner.state != 'approved':
                raise UserError(
                    _("Depositor '%s' is not approved.")
                    % partner.display_name
                )

            # Depositor cannot be a lending agency
            if partner.is_lending_agencies:
                raise UserError(
                    _("Depositor '%s' is a Lending Agency and cannot be used.")
                    % partner.display_name
                )

            # Validity dates are mandatory
            if not partner.valid_from:
                raise UserError(
                    _("Valid From date is not configured for Depositor '%s'.")
                    % partner.display_name
                )

            if not partner.valid_to:
                raise UserError(
                    _("Valid To date is not configured for Depositor '%s'.")
                    % partner.display_name
                )

            # Deposit date is mandatory
            if not rec.date:
                raise UserError(
                    _("Deposit Date is required.")
                )

            # Deposit date must be within validity period
            if rec.date < partner.valid_from:
                raise UserError(
                    _("Depositor '%s' is not valid for the Deposit Date.")
                    % partner.display_name
                )

            if rec.date > partner.valid_to:
                raise UserError(
                    _("Depositor '%s' is not valid for the Deposit Date.")
                    % partner.display_name
                )

        return True

    