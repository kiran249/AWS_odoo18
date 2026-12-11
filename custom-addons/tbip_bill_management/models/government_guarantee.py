import os
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError,UserError
from dateutil.relativedelta import relativedelta
MAX_TEXT_LENGTH = 250
MAX_FILE_SIZE_MB = 128
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".xls", ".xlsx", ".csv"}


class GovernmentGuarantee(models.Model):
    _name = "government.guarantee"
    _description = "Government Guarantee"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "name"
    _order = "id desc"

    name = fields.Char(
        string="Guarantee ID",
        readonly=True,
        copy=False,
        default=lambda self: _("New"),
        tracking=True,
    )

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
            
        ],
        default="draft",
        tracking=True,
    )

    guarantee_date = fields.Date(
        string="Guarantee Date",
        required=True,
        tracking=True,
        default=fields.Date.context_today,
    )

    agency_id = fields.Many2one(
        "res.partner",
        string="PSU/Government Agency",
        required=False,
        tracking=True,
        domain="[('is_company','=',True),('is_lending_agencies','=',False)]",
    )

    government_agency_id = fields.Many2one(
        "psu.government.agency",
        string="PSU/Government Agency",
        
    )

    bank_id = fields.Many2one(
        "res.partner",
        string="Bank / Financial Institution",
        required=True,
        domain=[("supplier_rank", ">", 0),("is_company", "=", True),],
        tracking=True,
    )
    
    proposal_attachment_ids = fields.Many2many(
        "ir.attachment",
        "government_guarantee_attachment_rel",
        "guarantee_id",
        "attachment_id",
        string="Proposal Documents",
    )

    loan_terms = fields.Html(
        string="Terms and Conditions",
    )

    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )

    loan_amount = fields.Monetary(
        string="Loan Amount",
        currency_field="currency_id",
        required=True,
    )
    paid_amount = fields.Monetary(
    string="Paid Amount",
        currency_field="currency_id",
        
    )

    outstanding_amount = fields.Monetary(
        string="Outstanding Amount",
        currency_field="currency_id",
        compute="_compute_outstanding_amount",
        store=True,
    )

    paid_bill_amount = fields.Monetary(
        compute="_compute_paid_bill_amount",
        store=False,
        currency_field="currency_id",
    )
    loan_duration = fields.Integer(
        string="Loan Duration (Months)",
    )

    expiry_date = fields.Date(
        string="Guarantee Expiry Date",
        compute="_compute_expiry_date",
        store=True,
    )


    interest_rate = fields.Float(
        string="Interest Rate (%)",
        digits=(16, 2),
    )

    repayment_schedule = fields.Binary(
        string="Repayment Schedule",
        attachment=True,
    )

    repayment_schedule_filename = fields.Char(
        string="Repayment Schedule Filename",
    )

    remarks = fields.Text(
        string="Remarks",
        translate=True,
    )

    supervisor_id = fields.Many2one(
        "res.users",
        string="Supervisor",
    )
    bill_ids = fields.One2many(
        "account.move",
        "government_guarantee_id",
        string="Vendor Bills",
    )

    bill_count = fields.Integer(
        compute="_compute_bill_count",
    )

    justification = fields.Text(
        string="Justification",
        translate=True,
        
    )

    justification_file = fields.Binary(
        string="Justification Attachment",
        attachment=True,
    )

    justification_file_filename = fields.Char(
        string="Justification Filename",
    )
   
    guarantee_type = fields.Selection(
        [
            ('onlending_guarantee', 'Onlending Guarantee'),
            ('loan_guarantee', 'Loan Guarantee'),
            ('ppp_guarantee', 'PPP Guarantee'),
        ],
        string='Guarantee Type',
        tracking=True,
    )

    recovery_invoice_ids = fields.One2many(
        "account.move",
        "recovery_guarantee_id",
        string="Recovery Invoices",
    )

    recovery_invoice_count = fields.Integer(
        compute="_compute_recovery_invoice_count",
    )

    recovery_received_amount = fields.Monetary(
        string="Recovered from SOE",
        currency_field="currency_id",
        compute="_compute_recovery_received_amount",
    )

    @api.depends("recovery_invoice_ids")
    def _compute_recovery_invoice_count(self):
        for rec in self:
            rec.recovery_invoice_count = len(rec.recovery_invoice_ids)

    @api.depends(
        "recovery_invoice_ids.amount_total",
        "recovery_invoice_ids.amount_residual",
        "recovery_invoice_ids.state",
    )
    def _compute_recovery_received_amount(self):
        for rec in self:
            rec.recovery_received_amount = sum(
                inv.amount_total - inv.amount_residual
                for inv in rec.recovery_invoice_ids
                if inv.state == "posted"
            )

    def action_view_recovery_invoices(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Recovery Invoices"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.recovery_invoice_ids.ids)],
            "context": {
                "default_move_type": "out_invoice",
                "default_recovery_guarantee_id": self.id,
            },
        }

    @api.depends("guarantee_date", "loan_duration")
    def _compute_expiry_date(self):
        for record in self:
            if record.guarantee_date and record.loan_duration:
                record.expiry_date = (
                    record.guarantee_date
                    + relativedelta(months=record.loan_duration)
                )
            else:
                record.expiry_date = False
        
    @api.depends("loan_amount", "paid_amount","paid_bill_amount")
    def _compute_outstanding_amount(self):
        for record in self:
            record.outstanding_amount = record.loan_amount - record.paid_amount - record.paid_bill_amount


    @api.depends(
        "bill_ids.amount_total",
        "bill_ids.amount_residual",
        "bill_ids.state",
    )
    def _compute_paid_bill_amount(self):
        for rec in self:
               
            rec.paid_bill_amount = sum(
                bill.amount_total - bill.amount_residual
                for bill in rec.bill_ids
                if bill.state == "posted"
            )
            
    
    @api.depends("bill_ids")
    def _compute_bill_count(self):
        for rec in self:
            rec.bill_count = len(rec.bill_ids)


    def _get_soe_partner(self):
        self.ensure_one()
        return self.government_agency_id.partner_id

    @api.model
    def _binary_size(self, value):
        """Approximate real size in bytes of a base64 value without decoding it."""
        if not value:
            return 0
        if isinstance(value, str):
            value = value.encode()
        return len(value) * 3 // 4 - value.count(b"=", -2)

    # ---------- text fields: max 250 characters ----------
    @api.constrains("justification", "remarks")
    def _check_text_length(self):
        for rec in self:
            for fname in ("justification", "remarks"):
                value = rec[fname] or ""
                if len(value) > MAX_TEXT_LENGTH:
                    label = rec._fields[fname]._description_string(self.env)
                    raise ValidationError(_(
                        "%(field)s cannot exceed %(max)s characters (currently %(count)s).",
                        field=label, max=MAX_TEXT_LENGTH, count=len(value),
                    ))

    # ---------- binary fields: max 128 MB ----------
    @api.constrains("repayment_schedule", "justification_file")
    def _check_binary_size(self):
        for rec in self:
            for fname in ("repayment_schedule", "justification_file"):
                size = rec._binary_size(rec[fname])
                if size > MAX_FILE_SIZE_BYTES:
                    label = rec._fields[fname]._description_string(self.env)
                    raise ValidationError(_(
                        "%(field)s is too large (%(size).1f MB). Maximum allowed size is %(max)s MB.",
                        field=label, size=size / 1024 / 1024, max=MAX_FILE_SIZE_MB,
                    ))

    # ---------- many2many attachments: max 128 MB each ----------
    @api.constrains("proposal_attachment_ids")
    def _check_proposal_attachments_size(self):
        for rec in self:
            for att in rec.proposal_attachment_ids:
                if (att.file_size or 0) > MAX_FILE_SIZE_BYTES:
                    raise ValidationError(_(
                        "Attachment '%(name)s' is too large (%(size).1f MB). "
                        "Maximum allowed size is %(max)s MB per file.",
                        name=att.name, size=att.file_size / 1024 / 1024, max=MAX_FILE_SIZE_MB,
                    ))

    @api.constrains(
        "repayment_schedule", "repayment_schedule_filename",
        "justification_file", "justification_file_filename",
        "proposal_attachment_ids",
    )
    def _check_allowed_file_types(self):
        allowed_txt = ", ".join(sorted(ALLOWED_EXTENSIONS))

        for rec in self:
            # single-file binary fields
            for fname, filename_field in (
                ("repayment_schedule", "repayment_schedule_filename"),
                ("justification_file", "justification_file_filename"),
            ):
                if not rec[fname]:
                    continue
                filename = rec[filename_field] or ""
                ext = os.path.splitext(filename)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    label = rec._fields[fname]._description_string(self.env)
                    raise ValidationError(_(
                        "%(field)s: file type '%(ext)s' is not allowed. "
                        "Allowed types: %(allowed)s.",
                        field=label, ext=ext or _("unknown"), allowed=allowed_txt))

            # multiple attachments
            for att in rec.proposal_attachment_ids:
                ext = os.path.splitext(att.name or "")[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    raise ValidationError(_(
                        "Attachment '%(name)s': file type '%(ext)s' is not allowed. "
                        "Allowed types: %(allowed)s.",
                        name=att.name, ext=ext or _("unknown"), allowed=allowed_txt))

    @api.constrains(
        "loan_amount",
        "paid_amount",
        "outstanding_amount",
        "paid_bill_amount",
        "loan_duration",
        "interest_rate",
        "guarantee_date",
        "expiry_date",
    )
    def _check_guarantee_values(self):
        for record in self:

            # Loan Amount
            if record.loan_amount <= 0:
                raise ValidationError(
                    _("Loan Amount must be greater than zero.")
                )

            # Paid Amount
            if record.paid_amount < 0:
                raise ValidationError(
                    _("Paid Amount cannot be negative.")
                )

            if record.paid_amount > record.loan_amount:
                raise ValidationError(
                    _("Paid Amount cannot be greater than Loan Amount.")
                )

            # Outstanding Amount
            if record.outstanding_amount < 0:
                raise ValidationError(
                    _("Outstanding Amount cannot be negative.")
                )

            if record.outstanding_amount > record.loan_amount:
                raise ValidationError(
                    _("Outstanding Amount cannot be greater than Loan Amount.")
                )

            # Paid Bill Amount
            if record.paid_bill_amount < 0:
                raise ValidationError(
                    _("Paid Bill Amount cannot be negative.")
                )

            if record.paid_bill_amount > record.loan_amount:
                raise ValidationError(
                    _("Paid Bill Amount cannot be greater than Loan Amount.")
                )

            # Total Paid Amount
            total_paid = (
                record.paid_amount
                + record.paid_bill_amount
            )

            if total_paid > record.loan_amount:
                raise ValidationError(
                    _(
                        "Paid Amount + Paid Bill Amount cannot be "
                        "greater than Loan Amount."
                    )
                )

            # Loan Duration
            if record.loan_duration <= 0:
                raise ValidationError(
                    _("Loan Duration must be greater than zero.")
                )

            # Interest Rate
            if record.interest_rate <= 0:
                raise ValidationError(
                    _("Interest Rate must be greater than zero.")
                )

            if record.interest_rate > 100:
                raise ValidationError(
                    _("Interest Rate cannot be greater than 100%.")
                )

            # Guarantee Expiry Date
            if (
                record.guarantee_date
                and record.expiry_date
                and record.expiry_date < record.guarantee_date
            ):
                raise ValidationError(
                    _(
                        "Guarantee Expiry Date cannot be earlier "
                        "than Guarantee Date."
                    )
                )
                
    @api.model
    def create(self, vals):
        if vals.get("name", _("New")) == _("New"):
            vals["name"] = self.env["ir.sequence"].next_by_code(
                "government.guarantee"
            ) or _("New")
        return super().create(vals)

    

    def action_reset_to_draft(self):
        self.write({"state": "draft"})
    

    # @api.constrains("paid_bill_amount", "outstanding_amount")
    # def _check_paid_bill_amount(self):
    #     for rec in self:
    #         if rec.paid_bill_amount > rec.outstanding_amount:
    #             raise ValidationError(_(
    #                 "The Paid Bill Amount cannot be greater than the Outstanding Amount."
    #             ))
            
    def action_create_bill(self):
        self.ensure_one()

       

        segment1 = self.env["account.analytic.account"].search(
            [("code", "=", "1000000090000000")], limit=1
        )

        if not segment1:
            raise ValidationError(_("Organization with code 1000000090000000 not found."))
        bill_type = self.env["bill.type"].search(
            [("bill_type", "=", "contingent_liability_bill")],
            limit=1,
        )

        if not bill_type:
            raise ValidationError(_("Contingent Liability Bill type not found."))

        product = self.env["product.product"].search(
            [("is_contingent", "=", True)],
            limit=1,
        )

        if not product:
            raise ValidationError(
                _("No product configured as Contingent.")
            )

        bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.bank_id.id,
            "invoice_date": fields.Date.context_today(self),
            "bill_type_id": bill_type.id,
            "government_guarantee_id": self.id,
            "segment1": segment1.id,
        })

        self.env["account.move.line"].create({
            "move_id": bill.id,
            "product_id": product.id,
            "real_account_id" : product.property_account_expense_id.id,
            "name": product.display_name,
            "quantity": 1.0,
            
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "form",
            "res_id": bill.id,
            "target": "current",
        }

    def action_view_bill(self):
        self.ensure_one()

        return {
            "type": "ir.actions.act_window",
            "name": _("Vendor Bills"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.bill_ids.ids)],
            "context": {
                "default_government_guarantee_id": self.id,
                "default_move_type": "in_invoice",
            },
        }