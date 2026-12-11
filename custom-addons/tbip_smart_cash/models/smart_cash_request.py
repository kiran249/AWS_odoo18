from odoo import api, fields, models, _
from lxml import etree
from odoo.exceptions import ValidationError
import json
import base64
from markupsafe import Markup


class SmartCashRequest(models.Model):
    _name = "smart.cash.request"
    _description = "Smart Cash Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
   



    name = fields.Char(
        string="Request Number",
        default="New",
        copy=False,
        readonly=True,
        tracking=True,
    )

    request_date = fields.Date(
        string="Request Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
        ],
        string="Status",
        default="draft",
        tracking=True,
    )

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )

    # -------------------------------------------------------------------------
    # Chart of Accounts Mapping
    # -------------------------------------------------------------------------

    segment1 = fields.Many2one(
        "account.analytic.account",
        string="Segment 1",
    )

    segment2 = fields.Many2one(
        "account.analytic.account",
        string="Segment 2",
    )

    segment3 = fields.Many2one(
        "account.analytic.account",
        string="Segment 3",
    )

    segment4 = fields.Many2one(
        "account.analytic.account",
        string="Segment 4",
    )

    segment5 = fields.Many2one(
        "account.analytic.account",
        string="Segment 5",
    )

    segment6 = fields.Many2one(
        "account.analytic.account",
        string="Segment 6",
    )

    segment7 = fields.Many2one(
        "account.analytic.account",
        string="Segment 7",
    )

    segment8 = fields.Many2one(
        "account.analytic.account",
        string="Segment 8",
    )

    segment9 = fields.Many2one(
        "account.analytic.account",
        string="Segment 9",
    )

    segment10 = fields.Many2one(
        "account.analytic.account",
        string="Segment 10",
    )

    # -------------------------------------------------------------------------
    # Smart Cash Details
    # -------------------------------------------------------------------------

    # deposit_type_id = fields.Many2one(
    #     "public.deposit.type",
    #     string="Deposit Type",
    # )

    account_id = fields.Many2one(
        "account.account",
        string="Cash Balance GL Account",
        tracking=True,
       
    )

    purpose = fields.Text(
        string="Purpose",
        required=True,
    )

    

    ordonator_id = fields.Many2one(related="segment1.ordinator_id",string="Ordonator")



    currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id,
       
    )

    financial_limit = fields.Monetary(
        string="Financial Limit",
        currency_field="currency_id",
        required=True,
    )

    inactivity_days = fields.Integer(
        string="Inactivity Threshold (Days)",
        default=90,
       
    )


    attachment_ids = fields.Many2many(
        "ir.attachment",
        relation="smart_cash_request_attachment_rel",
        column1="request_id",
        column2="attachment_id",
        string="Supporting Documents",
    )

    remarks = fields.Text(
        string="Remarks",
    )


    journal_id = fields.Many2one(
        "account.journal",
        string="Smart Cash Journal",
        readonly=True,
        copy=False,
    )

    bank_id = fields.Many2one("res.bank",string="Bank", copy=False)
    bank_account_number = fields.Char(string="Account Number", copy=False)

    # bank_reference = fields.Char(
    #     string="Bank Reference",
    #     readonly=True,
    # )

    bank_advice_date = fields.Date(string="Advice Date", copy=False)
    bank_advice_generated = fields.Boolean(default=False)
    account_active=fields.Boolean(string="Active", copy=False)

    bank_advice_pdf = fields.Binary(
    string="Bank Advice",
    attachment=True,
    copy=False
    )

    bank_advice_filename = fields.Char(
        string="Filename", copy=False
    )

    account_opening_confirmation_pdf = fields.Binary(
    string="Smart Cash Account Opening Confirmation",
    attachment=True,
    copy=False,
    )

    account_opening_confirmation_filename = fields.Char(
        string="Filename",
        copy=False,
    )

    treasurer_id = fields.Many2one("res.users",string="Treasurer",tracking=True)
    treasurer_employee_id = fields.Char(string="Treasurer ID")
    bill_ids = fields.One2many(
        'account.move', 'smart_cash_request_id', string='Smart Cash Bills')

    paid_amount = fields.Monetary(
        string='Paid', compute='_compute_balance', store=True, currency_field='currency_id')
    settled_amount = fields.Monetary(
        string='Settled', compute='_compute_balance', store=True, currency_field='currency_id')
    remaining_balance = fields.Monetary(
        string='Remaining Balance', compute='_compute_balance', store=True,
        currency_field='currency_id',
        help="Financial Limit - Paid + Settled")
    
    @api.depends(
        'financial_limit',
        'bill_ids.state',
        'bill_ids.payment_state',
        'bill_ids.bill_type',
        'bill_ids.amount_total',
     
    )
    def _compute_balance(self):
        for req in self:
            posted = req.bill_ids.filtered(lambda m: m.state == 'posted')
            paid_bills = posted.filtered(
                lambda m: m.bill_type == 'smart_cash_request_bill'
                and m.payment_state in ('in_payment', 'paid'))
            settlements = posted.filtered(
                lambda m: m.bill_type == 'smart_cash_request_settlement_bill')
            req.paid_amount = sum(paid_bills.mapped('amount_total'))
            req.settled_amount = sum(settlements.invoice_line_ids.mapped('settlement_amount'))
            req.remaining_balance = req.financial_limit - req.paid_amount + req.settled_amount


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        # ── Build a lookup: field_name → plan (only for active plans) ──────────
        segment_plan_map = {}
        for plan in company_allowed_plans:
            seg = getattr(plan, 'segments', None)
            if seg and seg.startswith('segment'):
                segment_plan_map[seg] = plan

        # ── LIST / FORM: hide inactive columns, rename active ones ─────────────
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

            try:
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode('utf-8')
                )
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = segment_plan_map.get(field_name)

                if not plan:
                    # Hide inactive segment columns
                    node.set("invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                # Rename to plan name
                node.set("string", plan.name or field_name.capitalize())

                # Apply user-scoped domain
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                
                if field_name == 'segment1':
                    if allowed_ids:
                        domain = [
                            ('id', 'child_of', allowed_ids),
                            
                            ('block_entries', '=', False),
                        ]
                    else:
                        domain = [
                            ('plan_id', '=', plan.id),
                            
                            ('block_entries', '=', False),
                        ]
                else:
                    if allowed_ids:
                        domain = [
                            ('id', 'child_of', allowed_ids),
                            ('block_entries', '=', False),
                        ]
                    else:
                        domain = [
                            ('plan_id', '=', plan.id),
                            ('block_entries', '=', False),
                        ]
                
                node.set("domain", repr(domain))

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
        
    # @api.constrains("deposit_type_id")
    # def _check_cash_balance_deposit_type(self):
    #     for rec in self:
    #         if rec.deposit_type_id and not rec.deposit_type_id.is_cash_balance:
    #             raise ValidationError(
    #                 _("Only Cash Balance Deposit Types can be selected for Smart Cash Requests.")
    #             )
    

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "smart.cash.request"
                )
        return super().create(vals_list)
    


    @api.constrains("financial_limit")
    def _check_business_rules(self):
        for rec in self:

            if rec.financial_limit <= 0:
                raise ValidationError(
                    _("Financial Limit must be greater than zero.")
                )

            # if rec.inactivity_days <= 0:
            #     raise ValidationError(
            #         _("Inactivity Threshold must be greater than zero.")
            #     )
            

    def _create_smart_cash_journal(self):
        for rec in self:
            if rec.journal_id:
                continue

            journal = self.env["account.journal"].create({
                "name": f"Smart Cash - {rec.name}",
                "code": f"SC{rec.id}",
                "type": "bank",
                "is_smart_cash":True,
                "company_id": rec.company_id.id,
                "segment1":rec.segment1.id,
                "financial_limit":rec.financial_limit,
            })
            rec.journal_id = journal.id


    # def write(self, vals):
    #     res = super().write(vals)
    #     if vals.get("state") == "approved":
    #         for record in self:
    #             record._generate_bank_advice()
    #             record._generate_bank_advice_pdf()

    #     return res



    @api.constrains("segment1", "state")
    def _check_one_smart_cash_account_per_organization(self):
        for rec in self:
            if rec.state != "approved" or not rec.segment1:
                continue

            existing = self.search([
                ("id", "!=", rec.id),
                ("segment1", "=", rec.segment1.id),
                ("state", "=", "approved"),
            ], limit=1)

            if existing:
                raise ValidationError(_(
                    "One ministry can only have one Smart Cash account. A Smart Cash account already exists for the organization '%s'."
                ) % rec.segment1.display_name)
            
    
    def _generate_bank_advice(self):
        self.ensure_one()

        if self.bank_advice_generated:
            return

        self.write({
            "bank_advice_date": fields.Date.today(),
            "bank_advice_generated": True,
        })

    def _generate_bank_advice_pdf(self):
        self.ensure_one()

        pdf_content, _ = self.env["ir.actions.report"]._render_qweb_pdf(
            "tbip_smart_cash.action_report_smart_cash_bank_advice",
            self.ids,
        )

        self.write({
            "bank_advice_pdf": base64.b64encode(pdf_content),
            "bank_advice_filename": f"Bank Advice - {self.name}.pdf",
        })

    def action_confirm_bank_account(self):
        self.ensure_one()

        # Generate and store the confirmation received from the bank
        self._generate_account_opening_confirmation_pdf()

        # Create Smart Cash Journal
        self._create_smart_cash_journal()

        # Activate the account
        self.account_active = True

        # Notify users
        self._notify_smart_cash_activation()

      

    
    def _notify_smart_cash_activation(self):
        self.ensure_one()

        subject = "Smart Cash Request Activated"

        body = Markup("""
            Smart Cash Request <b>%s</b> has been activated.<br/><br/>

            <b>Organization:</b> %s<br/>
            <b>Smart Cash Journal:</b> %s<br/><br/>

            The Smart Cash Account is now ready for operational use.
        """) % (
            self.name,
            self.segment1.display_name,
            self.journal_id.name or "",
        )

        # -------------------------------------------------
        # Collect Users
        # -------------------------------------------------

        users = self.env["res.users"]

        # Request Creator
        if self.create_uid:
            users |= self.create_uid

        # HOD / Ordonator
        if self.ordonator_id:
            users |= self.ordonator_id

        # Tier Reviewers
        if self.review_ids:
            reviewer_users = self.review_ids.mapped("reviewer_id")
            users |= reviewer_users

        # Remove duplicates + inactive users
        users = users.filtered(
            lambda user: user.active
        ).exists()

        if not users:
            return

        # -------------------------------------------------
        # Send Notification
        # -------------------------------------------------

        partner_ids = users.mapped("partner_id").ids

        if partner_ids:
            self.message_post(
                body=body,
                partner_ids=partner_ids,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )
    
    def action_open_smart_cash_journal(self):
        self.ensure_one()

        if not self.journal_id:
            return False

        return {
            "type": "ir.actions.act_window",
            "name": "Smart Cash Journal",
            "res_model": "account.journal",
            "view_mode": "form",
            "res_id": self.journal_id.id,
            "target": "current",
        }
    
    def _generate_account_opening_confirmation_pdf(self):
        self.ensure_one()

        pdf_content, _ = self.env["ir.actions.report"]._render_qweb_pdf(
            "tbip_smart_cash.action_report_smart_cash_confirmation",
            self.ids,
        )

        self.write({
            "account_opening_confirmation_pdf": base64.b64encode(pdf_content),
            "account_opening_confirmation_filename":
                f"Smart Cash Account Opening Confirmation - {self.name}.pdf",
        })


    
    
    @api.onchange("treasurer_id")
    def _onchange_treasurer_id(self):
        for rec in self:
            if rec.treasurer_id and rec.treasurer_id.employee_ids:
                rec.treasurer_employee_id = (
                    rec.treasurer_id.employee_ids[0].employee_no
                )
            else:
                rec.treasurer_employee_id = False


    

            