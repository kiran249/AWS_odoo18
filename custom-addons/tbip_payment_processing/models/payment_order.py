from odoo import api, fields, models, api, _
from lxml import etree
from odoo.exceptions import UserError,ValidationError
from markupsafe import Markup
from odoo.tools import float_compare
import base64
import io

try:
    import openpyxl
except ImportError:
    openpyxl = None


import json

class PaymentOrder(models.Model):
    _name = "payment.order"
    _description = "Payment Order"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "name"
    _order = "id desc"

    name = fields.Char(
        string="Sequence",
        required=True,
        copy=False,
        readonly=True,
        default="New",
        tracking=True,translate=True
    )

    state = fields.Selection([
        ("draft", "Draft"),
        ("pending_approval", "Pending Approval"),
        ("approved", "Approved"),
    ], string="Status", default="draft", tracking=True)

    date = fields.Date(
        string="Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )

    fiscal_year_id = fields.Many2one(
        "account.fiscal.year",
        string="Fiscal Year",
        required=True,
        tracking=True,
    )

    segment1 = fields.Many2one(
    "account.analytic.account",
    string="Organization",
    tracking=True,required=True
    )

    segment2 = fields.Many2one(
    "account.analytic.account",
    string="Source of Fund",
    tracking=True
    )

    treasury_type = fields.Selection([
        ('', ''),
        ('central_treasury', 'State Treasury'),
        ('provincial_treasury', 'Provincial Treasury'),
        ('district_treasury', 'District Treasury'),
        ('self_processing', 'Self Processing'),
    ], string="Treasury Type", required=True, default='')

    treasury_bank_id = fields.Many2one(
    "account.journal",
    string="Treasury Bank",
    domain="[('type','in',('bank','cash')),('company_id','in',allowed_company_ids)]",
    tracking=True,
    required=True,)

    payment_request_line_ids = fields.One2many(
        "payment.order.line",
        "payment_order_id",
        string="Payment Request Lines",
    )

    payment_id = fields.Many2one(
        "account.payment"
    )

    sub_status_id = fields.Many2one("sub.status", string="Sub Status", readonly=True)

    payment_mode = fields.Many2one(
    "account.payment.mode",
    string="Payment Mode",
    domain="[('payment_category', '!=', 'cash'),('payment_type', '=', 'outbound')]")

    currency_id = fields.Many2one(
    'res.currency',
    string="Currency",
    default=lambda self: self.env.company.currency_id,)

    total_amount = fields.Monetary(
    string="Amount to be Paid",
    compute="_compute_total_amount",
    store=True,
    currency_field="currency_id", readonly=True)

    treasury_type_label = fields.Char(string="Treasury Type Selected", compute='_compute_selection_labels', store=True)
    payment_mode_label = fields.Char(string="Payment Mode selected", compute='_compute_selection_labels', store=True)

    report_html_body = fields.Html('Report Content', sanitize=False, default=lambda self: self._default_from_last())
    report_render_model = fields.Char(default='payment.order')
    payment_request_line_content = fields.Html(
        string="Payment Request Lines Table",
        sanitize=False,
        compute='_compute_report_tables',
        store=True,
    )
    sub_status_type = fields.Selection(
    related='sub_status_id.status_type',
    string='Sub Status Type',
    store=False)

    available_payment_method_line_ids = fields.Many2many(
    'account.payment.method.line',
    compute='_compute_payment_method_line_fields',)   # the list of valid options

    payment_method_line_id = fields.Many2one(
        'account.payment.method.line',
        string='Payment Method',
        readonly=False,          # editable
        store=True,              # persisted
        copy=False,
        compute='_compute_payment_method_line_id',       # sensible default
        domain="[('id', 'in', available_payment_method_line_ids)]",)


    payment_category = fields.Selection(
    related='payment_mode.payment_category',
    string='Payment Category',
    store=True)

    all_lines_issued = fields.Boolean(
    compute='_compute_all_lines_issued',
    store=True,)

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        ondelete="restrict",
        default=lambda self: self.env.company,
    )
    
    is_smart_cash = fields.Boolean(
        string="Smart Cash",
        default=False,
    )

    journal_balance = fields.Monetary(
        string="Current Bank Balance",
        compute='_compute_journal_balance',
        currency_field='currency_id',
    )
    balance_after_payment = fields.Monetary(
        string="Balance After Payment",
        compute='_compute_journal_balance',
        currency_field='currency_id',
    )

    cash_release_line_id = fields.Many2one(
    'cash.release.t2.line', string="Cash Release Line",
    compute='_compute_cash_release', store=True,
    )

    cash_total_allocation = fields.Monetary(
        string="Total Allocation", compute='_compute_cash_release',
        currency_field='currency_id',
    )

    cash_available_amount = fields.Monetary(
        string="Available for Payment", compute='_compute_cash_release',
        currency_field='currency_id',
    )

    cash_utilized_amount = fields.Monetary(
        string="Utilized Amount", compute='_compute_cash_release',
        currency_field='currency_id',
    )

    committed_in_flight_amount = fields.Monetary(
    string="Committed (Pending from Bank)",
    compute='_compute_cash_release',
    currency_field='currency_id',
    store=False,
    help="Amount from other orders on the same weekly release that are "
         "submitted or approved but not yet paid by the bank.",
    )

    balance_after_commitments = fields.Monetary(
        string="Available After Commitments",
        compute='_compute_cash_release',
        currency_field='currency_id',
        store=False,
        help="Cash release available for payment, minus all "
            "in-flight commitments for the same week.",
    )

    cash_balance_state = fields.Selection([
    ('below', 'Below'),
    ('meets', 'Meets'),
    ('exceeds', 'Exceeds'),
    ('none', 'No Limit'),], compute='_compute_cash_release', string="Cash Plan Status")

    is_consolidated_fund = fields.Boolean(
    related='segment2.is_consolidated_fund')
    

    @api.depends('segment1', 'segment2', 'segment2.is_consolidated_fund', 'date', 'total_amount')
    def _compute_cash_release(self):
        CashLine = self.env['cash.release.t2.line']
        for rec in self:
            # Defaults: cash release check not applicable
            rec.cash_release_line_id = CashLine
            rec.cash_total_allocation = 0.0
            rec.cash_available_amount = 0.0
            rec.cash_utilized_amount = 0.0
            rec.committed_in_flight_amount = 0.0
            rec.balance_after_commitments = 0.0
            rec.cash_balance_state = 'none'

            # Run only for Consolidated Fund
            if not (rec.segment2.is_consolidated_fund and rec.segment1 and rec.date):
                continue

            line = CashLine.search([
                ('segment1', '=', rec.segment1.id),
                ('release_id.state', '=', 'approved'),
                ('release_id.date_from', '<=', rec.date),
                ('release_id.date_to', '>=', rec.date),
            ], limit=1)
            if not line:
                continue

            rec.cash_release_line_id = line
            rec.cash_total_allocation = line.total_allocation_amount
            rec.cash_available_amount = line.available_payment_amount
            rec.cash_utilized_amount = line.utilized_amount

            # In-flight commitment from OTHER consolidated-fund orders on the same release line
            pending_orders = self.env['payment.order'].search([
                ('id', '!=', rec._origin.id or rec.id),
                ('segment1', '=', rec.segment1.id),
                ('segment2.is_consolidated_fund', '=', True),
                ('cash_release_line_id', '=', line.id),
                ('state', '=', 'approved'),
            ])
            pending_lines = pending_orders.payment_request_line_ids.filtered(
                lambda l: l.payment_request_id.payment_state not in
                        ('paid', 'rejected', 'cancelled', 'bounced')
            )
            committed = sum(pending_lines.mapped('amount'))

            pending_lines_from_same_order = rec.payment_request_line_ids.filtered(
                lambda l: l.payment_request_id.payment_state not in
                        ('paid', 'rejected', 'cancelled', 'bounced')
            )

            same_order_total_pending_amount = sum(pending_lines_from_same_order.mapped('amount'))

            total_commited = committed

            rec.committed_in_flight_amount = total_commited
            rec.balance_after_commitments = line.available_payment_amount - total_commited

            cmp = float_compare(rec.balance_after_commitments, rec.total_amount,
                                precision_rounding=rec.currency_id.rounding)
            rec.cash_balance_state = 'exceeds' if cmp < 0 else ('meets' if cmp == 0 else 'below')


    @api.onchange('total_amount', 'segment1', 'segment2', 'date')
    def _onchange_cash_balance_warn(self):
        if not self.segment2.is_consolidated_fund or not self.cash_release_line_id:
            return
        cmp = float_compare(self.balance_after_commitments, 0.0,
                            precision_rounding=self.currency_id.rounding)
        if cmp < 0:
            return {'warning': {
                'title': _("Exceeds Cash Release Plan"),
                'message': _("This order exceeds the weekly release by %s.",
                            self.currency_id.format(abs(self.balance_after_commitments))),
            }}
        elif cmp == 0:
            return {'warning': {
                'title': _("Meets Cash Release Plan"),
                'message': _("This order exactly consumes the remaining weekly release."),
            }}
        # below → no warning, silently fine


    # @api.depends('treasury_bank_id', 'total_amount', 'segment2', 'segment2.is_earmarked_fund')
    # def _compute_journal_balance(self):
    #     for order in self:
    #         balance = 0.0
    #         account = order.treasury_bank_id.default_account_id
    #         if order.segment2.is_earmarked_fund and account:
    #             self.env['account.move.line'].flush_model(['balance', 'account_id', 'move_id'])
    #             self.env['account.move'].flush_model(['state'])
    #             self.env.cr.execute("""
    #                 SELECT COALESCE(SUM(aml.balance), 0.0)
    #                 FROM account_move_line aml
    #                 JOIN account_move m ON m.id = aml.move_id
    #                 WHERE aml.account_id = %s
    #                 AND m.state = 'posted'
    #             """, (account.id,))
    #             balance = self.env.cr.fetchone()[0]
    #         order.journal_balance = balance
    #         order.balance_after_payment = balance - (order.total_amount or 0.0) if balance or order.segment2.is_earmarked_fund else 0.0


    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id(self):
        """Set Date to today's day/month in the selected fiscal year."""
        fy = self.fiscal_year_id
        if not fy or not fy.date_from:
            return
        today = fields.Date.context_today(self)
        year = fy.date_from.year
        try:
            self.date = today.replace(year=year)
        except ValueError:            # 29 Feb in a non-leap year
            self.date = today.replace(year=year, day=28)


    def _get_account_posted_balance(self, account):
        """Posted balance of a GL account (e.g. a bank journal's default account)."""
        if not account:
            return 0.0
        # make sure pending ORM writes are in the DB before raw SQL
        self.env['account.move.line'].flush_model(['balance', 'account_id', 'move_id'])
        self.env['account.move'].flush_model(['state'])
        self.env.cr.execute("""
            SELECT COALESCE(SUM(aml.balance), 0.0)
            FROM account_move_line aml
            JOIN account_move m ON m.id = aml.move_id
            WHERE aml.account_id = %s
            AND m.state = 'posted'
        """, (account.id,))
        return self.env.cr.fetchone()[0]

    @api.depends('treasury_bank_id', 'treasury_bank_id.default_account_id', 'total_amount', 'segment2')
    def _compute_journal_balance(self):
        for order in self:
            balance = 0.0
            balance = order._get_account_posted_balance(order.treasury_bank_id.default_account_id)
            order.journal_balance = balance
            order.balance_after_payment = balance - (order.total_amount or 0.0)

    def _check_earmarked_fund_balance(self):
        """Block the order if an Earmarked / Extra-Budgetary Fund bank balance
        cannot cover the order total."""
        for order in self:
            # if not order.segment2.is_earmarked_fund:
            #     continue

            fund = order.segment2.display_name
            if not order.treasury_bank_id:
                raise UserError(_(
                    "Please select the bank for the selected Fund '%(fund)s' "
                    "before requesting validation.", fund=fund))

            account = order.treasury_bank_id.default_account_id
            if not account:
                raise UserError(_(
                    "Bank '%(bank)s' has no default account configured, so its balance "
                    "cannot be checked.", bank=order.treasury_bank_id.display_name))

            balance = order._get_account_posted_balance(account)
            total = order.total_amount or 0.0
            fmt = order.currency_id.format

            # if float_compare(balance, 0.0, precision_rounding=order.currency_id.rounding) <= 0:
            #     raise UserError(_(
            #         "Bank '%(bank)s' for the selected Fund '%(fund)s' has no "
            #         "available balance (%(bal)s).",
            #         bank=order.treasury_bank_id.display_name, fund=fund, bal=fmt(balance)))

            if float_compare(total, balance, precision_rounding=order.currency_id.rounding) > 0:
                raise UserError(_(
                    "Insufficient bank balance for this selected Fund '%(fund)s'.\n\n"
                    "Bank: %(bank)s\n"
                    "Available balance: %(bal)s\n"
                    "Order total: %(total)s\n"
                    "Shortfall: %(short)s",
                    fund=fund, bank=order.treasury_bank_id.display_name,
                    bal=fmt(balance), total=fmt(total), short=fmt(total - balance)))



    @api.depends('payment_request_line_ids.payment_state','payment_request_line_ids.payment_request_id.state')
    def _compute_all_lines_issued(self):
        for order in self:
            live = order.payment_request_line_ids.filtered(
                lambda l: l.payment_request_id.state != 'canceled')
            order.all_lines_issued = bool(live) and all(
                l.payment_state == 'issued' for l in live
            )


    _TABLE_TO_SOURCE = {
        # field_name: (source_o2m_field, builder_method, title)
        'payment_request_line_content': (
            'payment_request_line_ids',
            '_get_payment_request_lines_table_html',
            'Payment Request Lines',
        ),
    }

    # @api.depends('treasury_type', 'payment_mode')
    # def _compute_selection_labels(self):
    #     for rec in self:
    #         treasury_map = dict(rec._fields['treasury_type']._description_selection(rec.env))
    #         mode_map = dict(rec._fields['payment_mode']._description_selection(rec.env))
    #         rec.treasury_type_label = treasury_map.get(rec.treasury_type, rec.treasury_type or '')
    #         rec.payment_mode_label = mode_map.get(rec.payment_mode, rec.payment_mode or '')


    @api.depends('treasury_bank_id')   # only real fields here
    def _compute_payment_method_line_fields(self):
        for order in self:
            order.available_payment_method_line_ids = order.treasury_bank_id._get_available_payment_method_lines('outbound')

    @api.depends('treasury_bank_id')
    def _compute_payment_method_line_id(self):
        for order in self:
            available = order.treasury_bank_id._get_available_payment_method_lines('outbound')
            order.payment_method_line_id = available[:1]._origin or False

    @api.depends('treasury_type', 'payment_mode')
    def _compute_selection_labels(self):
        for rec in self:
            treasury_map = dict(
                rec._fields['treasury_type']._description_selection(rec.env)
            )

            rec.treasury_type_label = treasury_map.get(
                rec.treasury_type,
                rec.treasury_type or ''
            )

            rec.payment_mode_label = (
                rec.payment_mode.display_name
                if rec.payment_mode
                else ''
            )

    def _selection_labels(self, model_name, field_name):
        """Return {key: label} for a selection field, resolving
        callable/method-based selections. Empty dict if not a selection."""
        field = self.env[model_name]._fields.get(field_name)
        if not field or field.type != 'selection':
            return {}
        return dict(field._description_selection(self.env))

    @api.depends(
        'payment_request_line_ids',
        'payment_request_line_ids.segment1',
        'payment_request_line_ids.payment_request_id',
        'payment_request_line_ids.bill_no',
        'payment_request_line_ids.partner_id',
        'payment_request_line_ids.beneficiary_bank_account_id',
        'payment_request_line_ids.amount',
        'payment_request_line_ids.amount_received',
        'payment_request_line_ids.state',
        'payment_request_line_ids.payment_state',
    )
    def _compute_report_tables(self):
        for record in self:
            for field_name, (source, method, title) in record._TABLE_TO_SOURCE.items():
                lines = getattr(record, source)
                html = getattr(record, method)(lines, title)
                record[field_name] = Markup(html) if html else False

    def _get_qr_code(self, value=None, width=200, height=200):
        self.ensure_one()
        img = self.env["ir.actions.report"].barcode(
            barcode_type="QR",
            value=value or self.name,
            width=width,
            height=height,
        )
        return base64.b64encode(img).decode()


    def _get_barcode(self, value=None, width=600, height=100):
        self.ensure_one()
        img = self.env["ir.actions.report"].barcode(
            barcode_type="Code128",   # or Code39, EAN13, etc.
            value=value or self.name,
            width=width,
            height=height,
            humanreadable=1,          # prints the value under the bars
        )
        return base64.b64encode(img).decode()


    def _get_payment_request_lines_table_html(self, lines, title):
        if not lines:
            return ''

        th = "border:1px solid #999; padding:5px 6px; background:#d9d9d9; font-weight:bold; font-size:9px; text-align:center;"
        td = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:right;"
        tdl = "border:1px solid #ccc; padding:4px 5px; font-size:9px; text-align:left;"

        def fmt(val):
            try:
                return f"{float(val or 0):,.2f}"
            except Exception:
                return "0.00"

        f = lines[0]._fields

        # Pre-fetch selection maps for human-readable labels
        # fields_get resolves selections whether they're static lists,
        # method names, or callables — the raw .selection attribute may be a function.
        # sel_info = lines.fields_get(['state', 'payment_state'])
        # state_sel = dict(sel_info.get('state', {}).get('selection', []) or [])
        # payment_state_sel = dict(sel_info.get('payment_state', {}).get('selection', []) or [])
        model_name = lines._name
        state_sel = self._selection_labels(model_name, 'state')
        payment_state_sel = self._selection_labels(model_name, 'payment_state')

        # (column label, field_name, is_numeric)
        # Labels set explicitly to match the list view overrides.
        columns = [
            ('Budget Unit', 'segment1', False),
            ('Payment Reference', 'payment_request_display', False),
            ('Bill No', 'bill_no', False),
            ('Payee', 'partner_id', False),
            ('Vendor Bank Account', 'beneficiary_bank_account_id', False),
            ('Amount to be Paid', 'amount', True),
            ('Currency','currency_display',False)
        ]

        col_width = round(100.0 / len(columns), 2)
        header_html = ''.join(
            f'<th style="{th} width:{col_width}%;">{label}</th>' for label, _, _ in columns
        )

        html = f"""
        <div style="margin-top:14px; margin-bottom:6px;">
            <strong style="font-size:11px;">{title}</strong>
        </div>
        <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse:collapse; font-size:9px; table-layout:fixed;" border="1">
            <thead>
                <tr>{header_html}</tr>
            </thead>
            <tbody>
        """

        totals = {'amount': 0.0, 'amount_received': 0.0}

        def cell_value(line, field_name, is_numeric):
            val = getattr(line, field_name, False)
            if is_numeric:
                return fmt(val)
            # selection fields -> readable label
            if field_name == 'state':
                return state_sel.get(val, val or '')
            if field_name == 'payment_state':
                return payment_state_sel.get(val, val or '')
            # relational fields -> display_name
            if hasattr(val, 'display_name'):
                return val.display_name if val else ''
            # plain char/text
            return val or ''

        for line in lines:
            totals['amount'] += line.amount or 0
            row_html = ''.join(
                f'<td style="{td if is_numeric else tdl}">{cell_value(line, field_name, is_numeric)}</td>'
                for _, field_name, is_numeric in columns
            )
            html += f"<tr>{row_html}</tr>"

        # TOTAL row: span all leading (non-numeric) columns, then show totals
        # under each numeric column in order.
        numeric_cols = [c for c in columns if c[2]]
        # count trailing non-numeric columns (state, payment_state) that come
        # AFTER the last numeric column, so the total row aligns correctly.
        last_numeric_idx = max(i for i, c in enumerate(columns) if c[2])
        leading_span = last_numeric_idx - len(numeric_cols) + 1
        trailing_cols = columns[last_numeric_idx + 1:]

        total_cells = f'<td style="{tdl}" colspan="{max(leading_span, 1)}">TOTAL</td>'
        for _, field_name, _ in numeric_cols:
            total_cells += f'<td style="{td}">{fmt(totals.get(field_name, 0))}</td>'
        for _ in trailing_cols:
            total_cells += f'<td style="{tdl}"></td>'

        html += f"""
            <tr style="font-weight:bold; background:#f0f0f0;">{total_cells}</tr>
        </tbody></table></div>
        """
        return html

    def _render_report_body(self):
        self.ensure_one()
        if not self.report_html_body:
            return Markup('')
        rendered = self.env['mail.render.mixin']._render_template(
            self.report_html_body,
            'payment.order',
            self.ids,
            engine='qweb',
        )
        return Markup(rendered.get(self.id, ''))
    

    def _default_from_last(self):
        last = self.search([], order='id desc', limit=1)
        return last.report_html_body if last else False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("payment.order") or "New"
        return super().create(vals_list)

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
    
    def action_print_payment_report(self):
        self.ensure_one()
        return self.env.ref(
            'tbip_payment_processing.action_report_payment_order'
        ).report_action(self)
    
    # def action_fetch_payment_requests(self, raise_if_empty=True):
    #     self.ensure_one()

    #     # if not self.treasury_type:
    #     #     raise UserError(
    #     #         _("Please select Treasury Type in the Payment Order.")
    #     #     )

    #     self.payment_request_line_ids = [(5, 0, 0)]

    #     domain = [
    #         ("payment_id.treasury_type", "=", self.treasury_type),
    #         ("payment_id.state", "=", "pending_approval"),
    #     ]

    #     if self.segment1:
    #         domain.append(
    #             ("payment_id.segment1", "in", self.segment1)
    #         )

    #     if self.payment_mode:
    #         domain.append(("payment_id.payment_mode", "=", self.payment_mode.id))

    #     if self.treasury_bank_id:
    #         domain.append(
    #             ("payment_id.journal_id", "=", self.treasury_bank_id.id)
    #         )

    #     payment_lines = self.env["account.payment.line"].search(domain)

    #     # if not payment_lines:
    #     #     if raise_if_empty:
    #     #         raise ValidationError(
    #     #             _("Currently no payment requests are eligible "
    #     #             "for creating payment order.")
    #     #         )

    #     #     self.payment_request_line_ids = [(5, 0, 0)]
    #     #     return True

    #     line_vals = []

    #     SubStatus = self.env["sub.status"]
    #     active_sub_status = SubStatus.search([
    #         ("status_type", "=", "new"),
    #         ("model_ids.model", "=", self._name),
    #     ], limit=1)

    #     for payment_line in payment_lines:
    #         payment = payment_line.payment_id

    #         line_vals.append((0, 0, {
    #             "segment1": payment.segment1.id if payment.segment1 else False,
    #             "payment_request_id": payment.id,
    #             "bill_no": payment_line.name or False,
    #             "partner_id": payment.partner_id.id if payment.partner_id else False,
    #             "beneficiary_bank_account_id": (
    #                 payment.partner_bank_id.id
    #                 if payment.partner_bank_id
    #                 else False
    #             ),
    #             "amount": payment_line.all_amount or 0.0,
    #             "state": payment.state or False,
    #         }))

    #         category_sub_status = SubStatus.search([
    #         ("status_type", "=", "categorized"),
    #         ("model_ids.model", "=", self._name),
    #         ], limit=1)

    #         payment.write({'payment_release_type': 'batch','sub_status_id':category_sub_status.id})

    #     self.write({
    #         "payment_request_line_ids": [(5, 0, 0)] + line_vals,
    #         "sub_status_id": (
    #             active_sub_status.id
    #             if active_sub_status
    #             else False
    #         ),
    #     })



    #     return True

    def action_fetch_payment_requests(self, raise_if_empty=True):
        self.ensure_one()

        # Clear existing lines of the current payment order.
        self.payment_request_line_ids = [(5, 0, 0)]

        domain = [
            ("payment_id.treasury_type", "=", self.treasury_type),
            ("payment_id.state", "=", "approved"),
            ("payment_id.payment_state", "in", ('to_be_submitted','on_hold'))
        ]

        if self.segment1:
            domain.append(
                ("payment_id.segment1", "=", self.segment1.id)
            )

        if self.segment2:
            domain.append(
                ("payment_id.segment2", "=", self.segment2.id)
            )

        if self.payment_mode:
            domain.append(
                ("payment_id.payment_mode", "=", self.payment_mode.id)
            )

        # if self.treasury_bank_id:
        #     domain.append(
        #         ("payment_id.journal_id", "=", self.treasury_bank_id.id)
        #     )

        # if self.payment_method_line_id:
        #     domain.append(
        #         ("payment_id.payment_method_line_id", "=", self.payment_method_line_id.id)
        #     )

        # if self.location_id:
        #     domain.append(
        #         ("payment_id.location_id", "=", self.location_id.id)
        #     )

        # if self.cheque_book_id:
        #     domain.append(
        #         ("payment_id.cheque_book_id", "=", self.cheque_book_id.id)
        #     )

        # ---------------------------------------------------------
        # Exclude payments already added to ANOTHER payment order.
        # ---------------------------------------------------------
        # used_payment_ids = self.env["payment.order.line"].search([
        #     ("payment_order_id", "!=", self.id),
        #     ("payment_request_id", "!=", False),
        # ]).mapped("payment_request_id").ids

        # if used_payment_ids:
        #     domain.append(
        #         ("payment_id", "not in", used_payment_ids)
        #     )

        # Exclude payments already on ANOTHER order — EXCEPT on_hold ones,
        # which are allowed to be re-fetched into a new order after their
        # issue is resolved. New logic with on-hold condition:
        used_payment_ids = self.env["payment.order.line"].search([
            ("payment_order_id", "!=", self.id),
            ("payment_request_id", "!=", False),
            ("payment_request_id.payment_state", "!=", "on_hold"),
        ]).mapped("payment_request_id").ids

        if used_payment_ids:
            domain.append(("payment_id", "not in", used_payment_ids))

        payment_lines = self.env["account.payment.line"].search(domain)

        if not payment_lines:
            if raise_if_empty:
                raise ValidationError(
                    _(
                        "Currently no payment requests are eligible "
                        "for creating a payment order."
                    )
                )

            return True

        SubStatus = self.env["sub.status"]

        # Payment Order -> New status
        active_sub_status = SubStatus.search([
            ("status_type", "=", "new"),
            ("model_ids.model", "=", self._name),
        ], limit=1)

        # Payment -> Categorized status
        category_sub_status = SubStatus.search([
            ("status_type", "=", "categorized"),
            ("model_ids.model", "=", self._name),
        ], limit=1)

        fetched_payments = payment_lines.mapped("payment_id")
        held_payment_ids = fetched_payments.filtered(lambda p: p.payment_state == 'on_hold').ids

        line_vals = []

        for payment_line in payment_lines:
            payment = payment_line.payment_id

            line_vals.append((0, 0, {
                "segment1": (
                    payment.segment1.id
                    if payment.segment1
                    else False
                ),
                "segment2":(
                    payment.segment2.id
                    if payment.segment2
                    else False
                ),
                "payment_request_id": payment.id,
                "is_resubmitting": payment.id in held_payment_ids,
                "bill_no": payment_line.name or False,
                "partner_id": (
                    payment.partner_id.id
                    if payment.partner_id
                    else False
                ),
                "beneficiary_bank_account_id": (
                    payment.partner_bank_id.id
                    if payment.partner_bank_id
                    else False
                ),
                "amount": payment_line.all_amount or 0.0,
                "state": payment.state or False,
            }))

            # Update payment status
            # payment.write({
            #     "payment_release_type": "batch",
            #     "payment_state": "to_be_submitted",
            #     "sub_status_id": (
            #         category_sub_status.id
            #         if category_sub_status
            #         else False
            #     ),
            # })

        self.write({
            "payment_request_line_ids": line_vals,
            "sub_status_id": (
                active_sub_status.id
                if active_sub_status
                else False
            ),
        })

        # now that the new lines carry the audit flag, reset the held payments
        held = fetched_payments.filtered(lambda p: p.payment_state == 'on_hold')
        held.payment_state = 'to_be_submitted'

        return True
    

    # @api.onchange(
    # "treasury_type",
    # "segment1",
    # "payment_mode",
    # "treasury_bank_id",
    # "payment_request_line_ids.state")
    # def _onchange_payment_request_filters(self):
    #     for record in self:
    #         if not record.treasury_type:
    #             record.payment_request_line_ids = [(5, 0, 0)]
    #             return

    #         record.action_fetch_payment_requests(
    #             raise_if_empty=False
    #         )
    
    def action_get_bank_status(self):
        self.ensure_one()
        raise ValidationError("Please configure the banking details.")

        # Dummy method for now
        return True
    
    def action_reject_all(self):
        for rec in self:
            if rec.state == 'approved':
                raise UserError(
                    _(
                        "Payment Orders which are 'Approved' can't be rejected. Please restart if its necessary."
                    )
                )
            if rec.state in ["draft", "pending_approval"]:
                self.action_reset_to_draft(reject_all = True)
        return True
    
    @api.depends('payment_request_line_ids.amount','payment_request_line_ids.payment_request_id.state')
    def _compute_total_amount(self):
        for rec in self:
            live = rec.payment_request_line_ids.filtered(
                lambda l: l.payment_request_id.state != 'canceled')
            rec.total_amount = sum(live.mapped('amount'))

    def unlink(self):
        for order in self:
            if order.payment_request_line_ids:
                raise UserError(_(
                    "You can't delete a payment order that still has payments. "
                    "Clear its lines first, then delete it."))
        return super().unlink()

    def action_clear_selected_lines(self):
        self.ensure_one()

        selected_lines = self.payment_request_line_ids.filtered(
            lambda line: line.selected
        )

        selected_lines.unlink()

        return True
    

#-----------------------Excel Sheet Download & Upload for Payment status Updation--------------------
    def action_export_status_template(self):
        """Generate the fillable sheet keyed on Bill No."""
        self.ensure_one()
        if openpyxl is None:
            raise UserError(_("The 'openpyxl' library is required (pip install openpyxl)."))

        match_field = self.env['payment.status.import.wizard'].MATCH_FIELD
        status_labels = dict(
            self.env['account.payment']._fields['payment_state']
                ._description_selection(self.env))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Payment Status"
        # First header MUST be the match column the import reads.
        # export — first header must be the match column
        ws.append(["Voucher Number", "Vendor", "Amount Requested",
                "Amount Received", "Payment Status"])

        for line in self.payment_request_line_ids:
            payment = line.payment_request_id
            # skip line-wise rejected lines — their payment was cancelled, so
            # they're out of the bank cycle and don't belong on the sheet
            if not payment or payment.state == 'canceled':
                continue
            # first run: move freshly-created payments from the default to 'waiting'
            if payment.payment_state == 'to_be_submitted':
                payment.payment_state = 'waiting'
            ws.append([
                line[match_field] or '',
                line.partner_id.display_name or '',
                line.amount or 0.0,
                line.amount_received or 0.0,
                status_labels.get(payment.payment_state, ''),
            ])

        buf = io.BytesIO()
        wb.save(buf)
        attachment = self.env['ir.attachment'].create({
            'name': 'Payment_Status_%s.xlsx' % (self.name or self.id),
            'type': 'binary',
            'datas': base64.b64encode(buf.getvalue()),
            'res_model': 'payment.order',
            'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }
    
    def action_open_status_import(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Import Payment Status"),
            'res_model': 'payment.status.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payment_order_id': self.id},
        }
    
    @api.model
    def cron_recheck_payment_order_queue(self):
        """Daily sweep: re-evaluate every waiting payment order against the current
        GL balance of its treasury journal and promote whatever now fits (FCFS)."""
        waiting = self.search([
            ('state', '=', 'approved'),
            ('sub_status_id.status_type', '=', 'waiting'),
        ], order='date, id')
        if waiting:
            waiting._check_cash_limit_release_plan_for_payment_orders()

    def recheck_payment_order_queue(self):
        waiting = self.search([
            ('state', '=', 'approved'),
            ('sub_status_id.status_type', '=', 'waiting'),
        ], order='date, id')
        if waiting:
            waiting._check_cash_limit_release_plan_for_payment_orders()

    def _get_last_approval(self):
        self.ensure_one()
        approved = self.review_ids.filtered(
            lambda r: r.status == 'approved' and r.reviewed_date
        )
        if not approved:
            return self.env['tier.review']
        return approved.sorted('reviewed_date', reverse=True)[0]
    
    def _check_payment_mode_when_lines(self):
        for order in self:
            if order.payment_request_line_ids and not order.payment_mode:
                raise ValidationError(_("Please set a Payment Mode before adding lines."))
    

    

# ----------------------Fields and Methods after removal of payment request------------

    payment_release_type = fields.Selection(
        selection=[
            ('single', 'Single Payment'),
            ('batch', 'Batched Payments'),
        ],
        string="Payment Release Type",
        default='batch',
        required=True,
        tracking=True,)
    
    @api.constrains('payment_release_type', 'payment_request_line_ids')
    def _check_single_release_line_count(self):
        for order in self:
            if order.payment_release_type == 'single' and len(order.payment_request_line_ids) > 1:
                raise ValidationError(_(
                    "A Single Payment order can contain only one line. "
                    "Switch to Batched Payments to add more."))

    def action_fetch_bills(self, raise_if_empty=True):
        """Fetch eligible posted bills into this order and auto-create a payment
        request (account.payment) for each, in the background. The user never
        touches a separate request screen — the request is created already
        approved, and the order review governs from here."""
        self.ensure_one()

        if self.payment_release_type == 'single':
            raise UserError(_(
                "Fetching bills is only for Batched Payment orders. "
                "Add the single bill manually instead."))

        if not self.treasury_bank_id:
            raise UserError(_("Please select the Treasury Bank before fetching bills."))

        Payment = self.env["account.payment"]

        # ---- which bills are eligible -------------------------------------------
        # Mirrors the vetted bill_id domain already used on account.payment:
        # a posted vendor bill of this treasury type, not blacklisted, still owing.
        bill_domain = [
            ("move_type", "=", "in_invoice"),
            ("state", "=", "posted"),
            ("treasury_type", "=", self.treasury_type),
            ("sub_status_id.status_type", "=", "active"),
            ("amount_residual", ">", 0),
        ]
        if self.segment1:
            bill_domain.append(("segment1", "=", self.segment1.id))
        if self.segment2:
            bill_domain.append(("segment2", "=", self.segment2.id))

        # ---- skip bills that already have a LIVE payment request ----------------
        # One live request per bill: if a bill already drove a request (on this or
        # any other order), don't create a second one.
        used_bill_ids = Payment.search([
            ("bill_id", "!=", False),
            ("payment_state", "!=", "on_hold"),
            ("state", "!=", "canceled"),
        ]).mapped("bill_id").ids
        if used_bill_ids:
            bill_domain.append(("id", "not in", used_bill_ids))

        bills = self.env["account.move"].search(bill_domain)

        if not bills:
            if raise_if_empty:
                raise ValidationError(_(
                    "No eligible bills found for creating a payment order."))
            return True

        SubStatus = self.env["sub.status"]
        active_sub_status = SubStatus.search([
            ("status_type", "=", "new"),
            ("model_ids.model", "=", self._name),
        ], limit=1)

        # ---- create one payment request per bill, then an order line ------------
        line_vals = []
        for bill in bills:

            # reuse an existing held request for this bill; otherwise create one
            held = Payment.search([
                ("bill_id", "=", bill.id),
                ("payment_state", "=", "on_hold"),
                ("state", "in", Payment.BLOCKING_STATES),
            ], limit=1)
            payment = held or self._create_payment_request_for_bill(bill)


            line_vals.append((0, 0, {
                "segment1": bill.segment1.id or False,
                "segment2": bill.segment2.id or False,
                "payment_request_id": payment.id,
                "bill_id": bill.id,
                "is_resubmitting": bool(held),
                "bill_no": bill.name or False,
                "partner_id": bill.partner_id.id or False,
                "beneficiary_bank_account_id": bill.partner_bank_id.id or False,
                "amount": bill.amount_residual or 0.0,
                "state": payment.state or False,
            }))

        # NOTE: append, do NOT clear existing lines
        self.write({
            "payment_request_line_ids": line_vals,
            "sub_status_id": active_sub_status.id if active_sub_status else False,
        })

        # the reused held payments now go back for submission
        reused = self.payment_request_line_ids.filtered('is_resubmitting').mapped('payment_request_id')
        reused.sudo().write({'payment_state': 'to_be_submitted'})

        return True
    
    def _create_payment_request_for_bill(self, bill):
        self.ensure_one()
        payment = self.env['account.payment'].with_context(is_payment_request=True).sudo().create({
            "is_payment_request": True, "payment_type": "outbound", "partner_type": "supplier",
            "treasury_type": self.treasury_type, "bill_id": bill.id,
            "partner_id": bill.partner_id.id, "partner_bank_id": bill.partner_bank_id.id or False,
            "segment1": bill.segment1.id or False, "segment2": bill.segment2.id or False,
            "segment3": bill.segment3.id or False, "segment4": bill.segment4.id or False,
            "segment5": bill.segment5.id or False, "segment6": bill.segment6.id or False,
            "amount": bill.amount_residual, "memo": bill.name,
            "journal_id": self.treasury_bank_id.id,
            "payment_method_line_id": self.payment_method_line_id.id or False,
            "company_id": self.company_id.id, "date": self.date, "state": "approved",
        })
        payment.with_company(payment.company_id)._build_bill_allocation()
        return payment
    
    @api.constrains('payment_mode')
    def _check_payment_mode_not_cash(self):
        for order in self:
            if order.payment_mode and order.payment_mode.payment_category == 'cash':
                raise ValidationError(_(
                    "Cash payment mode is not allowed on a payment order."))
            
    def write(self, vals):
        res = super().write(vals)
        if 'payment_mode' in vals:
            lines = self.payment_request_line_ids
            payments = lines.payment_request_id
            if payments:
                payments.sudo().write({'payment_mode': vals['payment_mode']})
            bills = lines.bill_id
            if bills:
                bills.sudo().write({'payment_mode': vals['payment_mode']})
        return res



class PaymentOrderLine(models.Model):
    _name = "payment.order.line"
    _description = "Payment Order Line"

    payment_order_id = fields.Many2one(
        "payment.order",
        required=True,
        ondelete="cascade",
    )

    segment1 = fields.Many2one(
        "account.analytic.account",
        string="Budget Unit"
    )

    payment_request_id = fields.Many2one(
        "account.payment",
        string="Payment Reference",
    )

    bill_id = fields.Many2one(
        "account.move",
        string="Bill Number",
    )

    bill_no = fields.Char(string="Name",)

    partner_id = fields.Many2one(
        "res.partner",
        string="Vendor",
    )

    beneficiary_bank_account_id = fields.Many2one(
        "res.partner.bank",
        string="Beneficiary Bank Account",
    )

    amount = fields.Monetary(
        string="Amount Requested",
        currency_field="currency_id",
    )

    amount_received = fields.Monetary(
        string="Amount Received",
        currency_field="currency_id",
    )

    state = fields.Selection(
        related="payment_request_id.state",
        string="Status",
        store=True,
    )

    currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id,
    )

    # payment_state = fields.Selection(
    # related="payment_request_id.payment_state",
    # string="Bank Payment Status",
    # readonly=True,
    # store=True)

    payment_state = fields.Selection(
    selection="_selection_payment_state",   # <-- now REQUIRED, see below
    string="Bank Payment Status",
    compute="_compute_payment_state",
    store=True,
    readonly=True)

    voucher_number = fields.Char(
    related="payment_request_id.voucher_number",
    string="Voucher Number",
    store=True)

    selected = fields.Boolean(string='Select')

    currency_display = fields.Char(
    string="Currency",
    compute="_compute_currency_display")

    payment_request_display = fields.Char(
    string="Payment Reference",
    compute="_compute_payment_request_display")

    is_returned_for_correction = fields.Boolean(
    related="payment_request_id.is_returned_for_correction",
    store=True)

    is_resubmitting = fields.Boolean(
    string="Re Submitting",
    default=False,
    copy=False)

    payment_state_frozen = fields.Boolean(default=False, copy=False)

    segment2 = fields.Many2one(
    "account.analytic.account",
    string="Source of Fund",
    tracking=True
    )

    def _selection_payment_state(self):
        return self.env['account.payment']._fields['payment_state']._description_selection(self.env)
    
    @api.depends('payment_request_id.payment_state')
    def _compute_payment_state(self):
        for line in self:
            if line.payment_state_frozen:
                line.payment_state = 'on_hold'          # frozen — ignore the payment
            else:
                line.payment_state = line.payment_request_id.payment_state

    @api.constrains("payment_request_id", "payment_order_id")
    def _check_payment_request_already_used(self):
        for line in self:
            if not line.payment_request_id:
                continue

            duplicate_lines = self.search([
                ("id", "!=", line.id),
                ("payment_request_id", "=", line.payment_request_id.id),
                ("payment_order_id", "!=", line.payment_order_id.id),
                ("payment_state","!=", line.payment_state),
            ], limit=1)

            if duplicate_lines:
                raise ValidationError(
                    _(
                        "Payment Request %(payment)s is already added "
                        "to another Payment Order.",
                        payment=line.payment_request_id.display_name,
                    )
                )
    
    @api.depends("currency_id")
    def _compute_currency_display(self):
        for line in self:
            if line.currency_id:
                line.currency_display = (
                    f"{line.currency_id.symbol} {line.currency_id.name}"
                )
            else:
                line.currency_display = ""

    @api.depends("payment_request_id")
    def _compute_payment_request_display(self):
        for line in self:
            if line.payment_request_id:
                # line.payment_request_display = (
                #     f"{line.payment_request_id.state} payment {line.payment_request_id.partner_id.name}  {line.currency_id.symbol}{line.payment_request_id.amount}"
                # )
                line.payment_request_display = line.payment_request_id.name
            else:
                line.payment_request_display = ""

    # @api.onchange("state")
    # def onchange_line_state(self):
    #     self.payment_order_id.action_fetch_payment_requests()

    def action_review_plan(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Payment Request',
            'res_model': 'account.payment',
            'res_id': self.payment_request_id.id,
            'view_mode': 'form',
            'views': [
                (
                    self.env.ref(
                        'tbip_payment_processing.view_account_payment_form_treasury'
                    ).id,
                    'form',
                )
            ],
            'target': 'current',
            'context': {
                'is_payment_request': True,
                'default_payment_type': 'outbound',
                'default_partner_type': 'supplier',
                'search_default_outbound_filter': 1,
            },
            'domain': [('treasury_type', '!=', False)],
        }
    

    def _apply_release_type(self, orders):
        """Set payment_release_type on each payment based on how many lines
        its order currently has."""
        for order in orders:
            lines = order.payment_request_line_ids
            payments = lines.mapped('payment_request_id')
            if not payments:
                continue
            if len(lines) > 1:
                payments.payment_release_type = 'batch'
            elif len(lines) == 1:
                payments.payment_release_type = 'individual'

    def _blank_orphaned(self, payments):
        """Blank the field on payments no longer referenced by ANY line."""
        for payment in payments:
            still_used = self.env['payment.order.line'].search_count(
                [('payment_request_id', '=', payment.id)])
            if not still_used:
                payment.payment_release_type = False

    def write(self, vals):
        orders_before = self.mapped('payment_order_id')
        payments_before = self.mapped('payment_request_id')
        res = super().write(vals)
        # a line may have moved orders or changed its payment — recompute both sides
        self._apply_release_type(orders_before | self.mapped('payment_order_id'))
        self._blank_orphaned(payments_before - self.mapped('payment_request_id'))
        return res
    
    # def unlink(self):
    #     # capture BEFORE deletion — after super() these are unreadable
    #     orders = self.mapped('payment_order_id')
    #     removed_payments = self.mapped('payment_request_id')
    #     res = super().unlink()
    #     self._blank_orphaned(removed_payments)   # blank ones now off every line
    #     self._apply_release_type(orders)         # recompute what remains (2->1 => individual)
    #     return res
    
    # def unlink(self):
    #     payments = self.mapped('payment_request_id')
    #     res = super().unlink()
    #     for payment in payments:
    #         still_batched = self.env['payment.order.line'].search_count([
    #             ('payment_request_id', '=', payment.id)
    #         ])
    #         if not still_batched:
    #             payment.payment_release_type = 'individual'
    #     return res


    def action_open_payment_request(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Payment Request"),
            'res_model': 'account.payment',
            'res_id': self.payment_request_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',        # or 'current' to open with breadcrumb
            'context': {'is_payment_request': True},
        }
    
    def action_hold_payment(self):
        self.ensure_one()
        self.payment_request_id.payment_state = 'on_hold'
        # freeze every line currently linked to this payment request
        self.search([
            ('payment_request_id', '=', self.payment_request_id.id),
        ]).write({'payment_state_frozen': True})
        return True
    
    def action_open_cancel_wizard_line(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Cancel Payment"),
            'res_model': 'payment.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payment_id': self.payment_request_id.id},
        }
    


    # ---------------------------after Payment request removed-----------------------
    
    def unlink(self):
        orders = self.mapped('payment_order_id')
        payments = self.mapped('payment_request_id')

        state_labels = dict(
            self.env['account.payment']._fields['payment_state']._description_selection(self.env))
        for line in self:
            payment = line.payment_request_id
            if payment and payment.payment_state not in ('to_be_submitted', False):
                raise UserError(_(
                    "“%(ref)s” can't be removed — its payment is already '%(st)s'. "
                    "Hold or cancel it from the payment instead.",
                    ref=line.bill_no or payment.display_name,
                    st=state_labels.get(payment.payment_state, payment.payment_state),
                ))

        res = super().unlink()

        for payment in payments:
            still_used = self.env['payment.order.line'].search_count(
                [('payment_request_id', '=', payment.id)])
            if still_used:
                continue
            # Untouched request, but it carries a voucher Number — cancel (not delete)
            # to keep the audit trail, as the guard requires.
            if payment.payment_state in ('to_be_submitted', False) \
                    and payment.state not in ('posted', 'canceled'):
                payment.write({'due_line_ids': [(5, 0, 0)], 'due_cr_line_ids': [(5, 0, 0)]})
                payment.action_cancel()

        self._apply_release_type(orders)
        return res
    

    def _bill_taken_error(self, bill, payment, order_name):
        amount = payment.currency_id.format(payment.amount) if payment.currency_id else payment.amount
        vendor = payment.partner_id.display_name or _("this vendor")
        if order_name:
            return ValidationError(_(
                "This bill (%(bill)s) already has a pending payment request for "
                "%(vendor)s (%(amount)s) attached with %(order)s.",
                bill=bill.name, vendor=vendor, amount=amount, order=order_name))
        return ValidationError(_(
            "This bill (%(bill)s) already has a pending payment request for "
            "%(vendor)s (%(amount)s) that isn't attached to any payment order.",
            bill=bill.name, vendor=vendor, amount=amount))
    

    @api.constrains('bill_id', 'payment_order_id')
    def _check_bill_line(self):
        Payment = self.env['account.payment']
        for line in self:
            order = line.payment_order_id
            bill = line.bill_id

            # a line must reference a bill
            if not bill:
                raise ValidationError(_("Each line must be linked to a bill."))

            # order must be draft to add/change a bill
            if order.state != 'draft':
                raise ValidationError(_("Bills can only be added while the order is Draft."))

            # the bill must be eligible
            if bill.move_type != 'in_invoice' or bill.state != 'posted':
                raise ValidationError(_("Only posted vendor bills can be added."))
            if bill.sub_status_id.status_type == 'blacklisted':
                raise ValidationError(_("Bill %s is blacklisted.", bill.name))
            if bill.amount_residual <= 0:
                raise ValidationError(_("Bill %s is already fully paid.", bill.name))

            # the bill must match the order's grouping (same treasury bank/segment batch)
            if order.treasury_type and bill.treasury_type != order.treasury_type:
                raise ValidationError(_("Bill %s doesn't match the order's treasury type.", bill.name))
            if order.segment1 and bill.segment1 != order.segment1:
                raise ValidationError(_("Bill %s belongs to a different organization.", bill.name))
            if order.segment2 and bill.segment2 != order.segment2:
                raise ValidationError(_("Bill %s belongs to a different source of fund.", bill.name))

        
        # ---- no duplicates: one bill, one ACTIVE line, one live request -------
        # (on-hold lines/requests are reusable, so they don't count)
        other_lines = self.search([('id', '!=', line.id), ('bill_id', '=', bill.id)])
        blocking_lines = other_lines.filtered(
            lambda l: l.payment_request_id
            and l.payment_request_id.payment_state != 'on_hold'
            and l.payment_request_id.state != 'canceled'
        )
        if blocking_lines:
            bl = blocking_lines[:1]
            raise self._bill_taken_error(bill, bl.payment_request_id, bl.payment_order_id.name)

        blocking_payments = Payment.search([
            ('bill_id', '=', bill.id),
            ('id', '!=', line.payment_request_id.id),
            ('payment_state', '!=', 'on_hold'),
            ('state', '!=', 'canceled'),
        ])
        if blocking_payments:
            related = self.search([('payment_request_id', 'in', blocking_payments.ids)])[:1]
            raise self._bill_taken_error(
                bill, blocking_payments[:1], related.payment_order_id.name)

    
    @api.onchange('bill_id')
    def _onchange_line_bill_id(self):
        if self.bill_id:
            b = self.bill_id
            self.bill_no = b.name
            self.partner_id = b.partner_id
            self.beneficiary_bank_account_id = b.partner_bank_id
            self.segment1 = b.segment1
            self.segment2 = b.segment2
            self.amount = b.amount_residual

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines:
            # manual line: has a bill but no request yet -> create it now
            if line.bill_id and not line.payment_request_id:
                line.payment_request_id = line.payment_order_id._create_payment_request_for_bill(line.bill_id)
            if line.payment_request_id and not line.amount:
                line.amount = line.payment_request_id.amount
        self._apply_release_type(lines.mapped('payment_order_id'))
        return lines
    

    def _notify_line_rejection(self, bill, payment):
        self.ensure_one()
        order = self.payment_order_id
        user = self.env.user

        # recipients: bill creator + the bill's reviewers
        reviewer_users = bill.review_ids.mapped('done_by')
        recipients = (bill.create_uid | reviewer_users).filtered(
            lambda u: u.active and u.partner_id)
        recipient_partners = recipients.mapped('partner_id')

        mentions = Markup(' ').join(
            Markup('<a href="#" class="o_mail_redirect" data-oe-model="res.partner" '
                'data-oe-id="%s">@%s</a>') % (p.id, p.name)
            for p in recipient_partners)

        body = Markup(
            "%s<br/>The payment request for bill <strong>%s</strong> "
            "was rejected by <strong>%s</strong> during review of payment order "
            "<strong>%s</strong>.<br/>Kindly reverse the budget encumbrance raised "
            "against this bill."
        ) % (
            mentions,
            bill.name or '',
            user.name,
            order.name or '',
        )

        bill.message_post(
            body=body,
            subject=_("Payment Rejected During Payment Order Review"),
            partner_ids=recipient_partners.ids,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )

        bill.activity_schedule(
            act_type_xmlid='mail.mail_activity_data_todo',
            summary=_("Reverse encumbrance — payment rejected in review"),
            note=_("Payment %(voucher)s for bill %(bill)s was rejected during review of "
                "payment order %(order)s by %(user)s. Please reverse the budget "
                "encumbrance created for this bill.") % {
                'voucher': payment.voucher_number or payment.name or '',
                'bill': bill.name or '',
                'order': order.name or '',
                'user': user.name,
            },
            user_id=bill.create_uid.id,
        )
    
    def action_reject_line(self):
        self.ensure_one()
        payment = self.payment_request_id
        bill = payment.bill_id if payment else False

        # 1. notify the bill's creator + reviewers and create the to-do
        if payment and bill:
            self._notify_line_rejection(bill, payment)

        # 2. tag the bill "Payment Rejected by reviewer" and set its sub status to Rejected
        if bill:
            bill.set_rejected_sub_status()

        # 3. cancel the payment but KEEP the line (as a record of the rejection).
        #    Only an untouched, not-yet-posted payment can be cancelled.
        if payment and payment.payment_state in ('to_be_submitted', False) \
                and payment.state not in ('posted', 'canceled'):
            payment.write({'due_line_ids': [(5, 0, 0)], 'due_cr_line_ids': [(5, 0, 0)]})
            payment.action_cancel()

        return True


    # def init(self):
    #     self._cr.execute("""
    #         UPDATE payment_order_line
    #         SET payment_state_frozen = TRUE
    #         WHERE payment_state = 'on_hold'
    #     """)
    # --------------------------------cheque management----------------------------