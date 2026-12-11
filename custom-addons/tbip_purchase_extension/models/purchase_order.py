from odoo import fields, models,api, _
from lxml import etree
import json
from odoo.exceptions import ValidationError,UserError
from odoo.tools import float_compare
from collections import defaultdict
from odoo.http import request
import traceback, logging
_logger = logging.getLogger(__name__)
CLOSURE_REQUESTS = ('request_cancel', 'request_terminate')
CLOSURE_RESTORE_STATE = 'purchase'
LEVEL_FIELD = {                     # same as CONTROL_LEVEL_FIELD on account.move
    'group': 'account_chapter_id',
    'sub_group': 'account_sub_chapter_id',
}


class PurchaseOrderIfmis(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'auth.document.mixin']
    
    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')

    document_type = fields.Selection([
        ('po', 'Purchase Order'),
        ('contract', 'Contract'),
    ], string="Document Type",
    default=lambda self: self.env.context.get('default_document_type', 'po'),
    required=True,
    readonly=True,
    ) 
    # field for enabling domain filter to detect existing linkage
    justification_line_ids = fields.One2many(
        comodel_name='purchase.tolerance.justification',
        inverse_name='purchase_id',
        string='Justification',
    )
    procurement_title = fields.Char(string='Procurement Title', translate=True, tracking=True)
    project_type = fields.Selection(
        selection=[
            ('in_year', 'In-Year'),
            ('multi_year', 'Multi-Year')
        ],
        string='Contract Type',
        tracking=True,
        required=True,
        default="in_year"
    )
    start_date = fields.Date(
        string="Start Date",
        required=True,
    )

    end_date = fields.Date(
        string="End Date",
    )

    # ── Capital Project linkage ───────────────────────────────────────────────

    linked_project_id = fields.Many2one(
        'project.project',
        compute='_compute_linked_project',
        string='Capital Project',
        tracking=True
    )
    project_count = fields.Integer(compute='_compute_linked_project')
    procurement_plan_id = fields.Many2one(
        'procurement.plan',
        string='Procurement Plans',
        domain=[('state', '=', 'approved')],
        tracking=True
    )
    procurement_line_ids = fields.One2many(
        'purchase.order.procurement.line',
        'purchase_id',
        string='Procurement Lines',
        force_save="1",
        copy=True

    )
    subtotal_estimate_amount = fields.Float(
    string='Estimated Subtotal',
    compute='_compute_estimated_subtotal',
    store=True, tracking=True
    )
    # allowed_product_ids = fields.Many2many(
    # 'product.product',
    # compute='_compute_allowed_products'
    # )
    allowed_procurement_plan_line_ids = fields.Many2many(
    'procurement.plan.line',
    compute='_compute_allowed_procurement_plan_lines',
    )


    business_tax_amount = fields.Monetary(
        string="Business Tax",
        currency_field="currency_id", tracking=True
    )
    retention_amount = fields.Monetary(
        string="Retention Amount",
        currency_field="currency_id", tracking=True
    )
    funding_source = fields.Many2one(
        'account.analytic.account',
        string="Funding Source", tracking=True
    )
    allowed_organization_ids = fields.Many2many(
        "account.analytic.account",
        compute="_compute_allowed_organization_ids",
    )
    partner_domain = fields.Char(
        compute='_compute_partner_domain_html',
        store=False
    )

    
    def _get_conversion_date(self):
        self.ensure_one()
        return fields.Date.to_date(self.date_order) or fields.Date.context_today(self)

    def _get_company_rate(self):
        """1 unit of PO currency = rate units of company currency."""
        self.ensure_one()
        company_currency = self.company_id.currency_id
        if self.currency_id == company_currency:
            return 1.0
        # Odoo silently falls back to 1.0 when a currency has no rates at all
        if not self.currency_id.sudo().rate_ids:
            raise UserError(_("No exchange rate is defined for %s.", self.currency_id.name))
        return self.currency_id._get_conversion_rate(
            self.currency_id, company_currency, self.company_id, self._get_conversion_date())

    def _to_company_currency(self, amount):
        self.ensure_one()
        if not amount:
            return amount
        return self.company_id.currency_id.round(amount * self._get_company_rate())

    @api.depends('company_id')
    def _compute_partner_domain_html(self):
        today = fields.Date.today()   
        for rec in self:
            domain = (
                "[('supplier_rank','>',0),"
                "('state','=','approved'),"
                "('sub_status_id.status_type','=','active'),"
                "('valid_from','<=','%s'),"
                "('valid_to','>=','%s'),"
                "'|',('parent_id','=',False),('is_company','=',True)"
                "]"
            ) % (today, today)
            rec.partner_domain = domain

    @api.depends_context("uid")
    def _compute_allowed_organization_ids(self):
        user = self.env.user

        for order in self:
            if user.allowed_segment1_ids:
                order.allowed_organization_ids = user.allowed_segment1_ids
            else:
                order.allowed_organization_ids = self.env["account.analytic.account"].search([])
    # procurement_category_id = fields.Many2one('project.category',
    #     string="Project Category"
    # )
    # nature_id = fields.Many2one('project.nature',
    #     string="Project Nature"
    # )
    # output_type_id = fields.Many2one('project.output.type',
    #     string="Project Type Output"
    # ) 
    # sub_type_id = fields.Many2one('project.sub.type',
    #     string="Project Sub-type"
    # )
    procurement_method_id = fields.Char(
        string="Procurement Method", tracking=True
    )
    bidding_package_title = fields.Char(string="Bidding Package Title", tracking=True)
    bid_contract_id = fields.Char(string="Bid / Contract ID")
    recommended_bidder_id = fields.Many2one(
        'res.partner',
        string="Recommended Bidder", tracking=True
    )
    awarded_bidder_id = fields.Many2one(
        'res.partner',
        string="Awarded Bidder", tracking=True
    )
    announced_bid_price = fields.Monetary(
        string="Announced Bid Price",
        currency_field="currency_id", tracking=True
    )
    corrected_bid_price = fields.Monetary(
        string="Corrected Bid Price",
        currency_field="currency_id", tracking=True
    )
    publication_date = fields.Date(string="Publication Date", tracking=True)
    submission_date = fields.Date(string="Submission Date", tracking=True)
    opening_date = fields.Date(string="Opening Date", tracking=True)
    evaluation_start_date = fields.Date(string="Evaluation Start Date", tracking=True)
    approval_date = fields.Date(string="Approval Date", tracking=True)
    award_publication_date = fields.Date(string="Award Publication Date", tracking=True)
    bids_issued = fields.Integer(string="No: Issued Bids", tracking=True)
    bids_received = fields.Integer(string="No: Recieved Bids", tracking=True)
    responsive_bids = fields.Integer(string="No: Responsive Bids", tracking=True)
    rejected_bids = fields.Integer(string="No: Reject Bids", tracking=True)
    complaint_count = fields.Integer(string="No: Complaints", tracking=True)
    complaint_resolution_date = fields.Date(string="Complaint Resolution Date", tracking=True)
    contracting_party = fields.Many2one(
    'res.partner',
    string="Contracting Party", tracking=True
    )
    contract_signing_date = fields.Date(string="Contract Signing Date", tracking=True)
    signed_amount = fields.Monetary(
        string="Signed Amount", tracking=True
    )
    planned_completion_date = fields.Date(string="Planned Completion", tracking=True)
    actual_completion_date = fields.Date(string="Completion Date", tracking=True)
    final_amount_paid = fields.Monetary(
        "Final Amount Paid",
        currency_field="currency_id", tracking=True
    )
    used_procurement_line_ids = fields.Many2many(
    'procurement.plan.line',
    compute='_compute_used_procurement_lines'
    )
    termination_ids = fields.One2many(
    'purchase.order.cancellation',
    'purchase_order_id',
    string="Termination History"
    )
    sub_status_id = fields.Many2one(
        'sub.status',
        string="Sub Status",
        readonly=True,
        domain=lambda self: [('model_ids.model', '=', self._name)],
    )

    sub_status_type = fields.Selection(
        related='sub_status_id.status_type',
        string="Sub Status Type",
        store=False,
    )
    show_tolerance_page = fields.Boolean(
    compute="_compute_show_tolerance_page"
    )
    show_tolerance_justification = fields.Boolean(
    compute="_compute_show_tolerance_justification"
    )
    contract_amount = fields.Monetary(
        string="Contract Amount",
        required=True,
        currency_field="currency_id",
        help="Maximum contract value."
    )

    # @api.constrains("start_date")
    # def _check_start_date(self):
    #     for record in self:
    #         if record.start_date and record.start_date < fields.Date.today():
    #             raise ValidationError(
    #                 "Start Date cannot be a past date."
    #             )
    def _get_conversion_date(self):
        self.ensure_one()
        return fields.Date.context_today(self)

    def _to_company_currency(self, amount):
        """PO currency -> company currency, at the PO's own rate date."""
        self.ensure_one()
        company_currency = self.company_id.currency_id
        if not amount or self.currency_id == company_currency:
            return amount
        # Odoo silently uses 1:1 when a currency has no rates at all, so fail loudly
        if not self.currency_id.sudo().rate_ids:
            raise UserError(_("No exchange rate is defined for %s.", self.currency_id.name))
        return self.currency_id._convert(
            amount, company_currency, self.company_id, self._get_conversion_date())
    
    @api.onchange('start_date', 'end_date')
    def _onchange_contract_period(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                if rec.end_date.year > rec.start_date.year:
                    rec.project_type = 'multi_year'
                else:
                    rec.project_type = 'in_year'

    @api.constrains('start_date', 'end_date', 'project_type')
    def _check_contract_type_matches_period(self):
        for rec in self:
            if rec.document_type == "contract":
                if rec.start_date and rec.end_date and rec.end_date.year > rec.start_date.year \
                        and rec.project_type != 'multi_year':
                    raise ValidationError(_(
                        "A contract spanning more than one calendar year must be Multi-Year.")) 
            
    def _check_payment_milestone_lines(self):
        for order in self:
            if order.document_type != 'contract':
                continue
            if not order.payment_milestone_ids:
                raise ValidationError(_(
                    "Contract '%s' cannot be submitted for approval without payment milestones. "
                    "Please add at least one milestone in the Payment Milestones tab."
                ) % order.name)

    def _check_contract_minimum_amount(self):
        for order in self:
            total = sum(order.order_line.filtered(lambda l: not l.display_type).mapped('price_total'))
            if order.amount_total <= 0 or total <= 0:
                raise ValidationError(_(
                    "Contract '%s' cannot be submitted for approval with a zero amount. "   
                ) % order.name)

    @api.constrains('contract_amount')
    def _check_contract_amount_positive(self):
        if self.env.registry._init:
            return
        for order in self:
            if order.document_type == 'contract' and order.contract_amount <= 0:
                raise ValidationError(_("Contract Amount must be greater than zero."))       
                               
    @api.constrains('contract_amount', 'order_line', 'order_line.price_total')
    def _check_contract_amount(self):
        for order in self:
            if order.document_type != 'contract':
                continue

            if order.contract_amount <= 0:
                continue

            total = sum(order.order_line.mapped('price_total'))

            if total > order.contract_amount:
                raise ValidationError(_(
                    "The total amount of all Order lines (%.2f) cannot exceed the Contract Amount (%.2f)."
                ) % (total, order.contract_amount))

    def _compute_show_tolerance_justification(self):
        tolerance = float(
            self.env['ir.config_parameter'].sudo().get_param(
                'tbip_purchase_extension.purchase_tolerance_limit',
                0.0
            )
        )
        for order in self:
            order.show_tolerance_justification = tolerance > 10

    @api.depends('justification_line_ids')
    def _compute_show_tolerance_page(self):
        for order in self:
            order.show_tolerance_page = bool(order.justification_line_ids)

    @api.depends('procurement_line_ids.procurement_plan_line_id')
    def _compute_used_procurement_lines(self):
        for order in self:
            order.used_procurement_line_ids = order.procurement_line_ids.mapped(
                'procurement_plan_line_id'
            )
    

    @api.depends('procurement_line_ids.procurement_plan_line_id')
    def _compute_allowed_procurement_plan_lines(self):
        for order in self:
            order.allowed_procurement_plan_line_ids = (
                order.procurement_line_ids.mapped('procurement_plan_line_id')
            )

    # @api.depends('procurement_line_ids.procurement_plan_line_id')
    # def _compute_allowed_products(self):
    #     for order in self:
    #         if not order.procurement_line_ids:
    #             # No procurement line selected -> don't restrict
    #             order.allowed_product_ids = [(5, 0, 0)]
    #             continue   
    #         order.allowed_product_ids = order.procurement_line_ids.mapped(
    #             'procurement_plan_line_id.product_detail_ids.product_id'
    #         )


    @api.depends('procurement_line_ids.estimate_amounts')
    def _compute_estimated_subtotal(self):
        for rec in self:
            rec.subtotal_estimate_amount = sum(
                rec.procurement_line_ids.mapped('estimate_amounts')
            ) 

    @api.constrains('order_line', 'currency_id', 'date_order')
    def _check_procurement_remaining_balance(self):
        PurchaseLine = self.env['purchase.order.line']

        for order in self:
            company_currency = order.company_id.currency_id
            plan_totals = defaultdict(float)

            # Current PO total (including tax), company currency
            for line in order.order_line.filtered(
                lambda l: l.procurement_plan_line_id and not l.display_type
            ):
                plan_totals[line.procurement_plan_line_id.id] += line.converted_total

            for plan_id, current_po_total in plan_totals.items():
                plan_line = self.env['procurement.plan.line'].browse(plan_id)

                # Other purchase orders (including tax), company currency
                other_po_total = sum(PurchaseLine.search([
                    ('procurement_plan_line_id', '=', plan_id),
                    ('order_id', '!=', order.id),
                    ('order_id.state', '!=', 'cancel'),
                ]).mapped('converted_total'))

                utilized = other_po_total + current_po_total
                available = plan_line.estimated_amounts - utilized

                if float_compare(available, 0.0, precision_rounding=company_currency.rounding) < 0:
                    raise ValidationError(_(
                        "Insufficient balance for %(line)s\n\n"
                        "Estimated Budget : %(estimate).2f %(cur)s\n"
                        "Already Utilized : %(utilized).2f %(cur)s\n"
                        "Current Contract : %(current).2f %(cur)s\n"
                        "Remaining        : %(remaining).2f %(cur)s"
                    ) % {
                        'line': plan_line.display_name,
                        'estimate': plan_line.estimated_amounts,
                        'utilized': other_po_total,
                        'current': current_po_total,
                        'remaining': available,
                        'cur': company_currency.name,
                    })
    # @api.constrains('order_line', 'currency_id')
    # def _check_procurement_remaining_balance(self):
    #     PurchaseLine = self.env['purchase.order.line']

    #     for order in self:
    #         plan_totals = defaultdict(float)

    #         # Current PO Total (Including Tax)
    #         for line in order.order_line.filtered(
    #             lambda l: l.procurement_plan_line_id and not l.display_type
    #         ):
    #             # plan_totals[line.procurement_plan_line_id.id] += line.price_total
    #              plan_totals[line.procurement_plan_line_id.id] += line.price_total_company

    #         for plan_id, current_po_total in plan_totals.items():
    #             plan_line = self.env['procurement.plan.line'].browse(plan_id)

    #             # Other Purchase Orders (Including Tax)
    #             other_po_total = sum(
    #                 PurchaseLine.search([
    #                     ('procurement_plan_line_id', '=', plan_id),
    #                     ('order_id', '!=', order.id),
    #                     ('order_id.state', '!=', 'cancel'),
    #                 ]).mapped('price_total_company')
    #             )

    #             utilized = other_po_total + current_po_total
    #             available = plan_line.estimated_amounts - utilized

    #             if float_compare(available, 0.0,
    #                              precision_rounding=order.company_id.currency_id.rounding) < 0:
    #                 raise ValidationError(_(
    #                     "Insufficient balance for %(line)s\n\n"
    #                     "Estimated Budget : %(estimate).2f\n"
    #                     "Already Utilized : %(utilized).2f\n"
    #                     "Current Contract : %(current).2f\n"
    #                     "Remaining        : %(remaining).2f"
    #                 ) % {
    #                     'line': plan_line.display_name,
    #                     'estimate': plan_line.estimated_amounts,
    #                     'utilized': other_po_total,
    #                     'current': current_po_total,
    #                     'remaining': available,
    #                 })

                
    def _compute_linked_project(self):
        Project = self.env['project.project']
        for po in self:
            project = Project.search([('contract_ids', '=', po.id)], limit=1)
            po.linked_project_id = project
            po.project_count = 1 if project else 0

    def action_create_project(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Capital Project',
            'res_model': 'project.project',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_is_contract_enabled': True,
                'default_from_contract': True,
                'default_contract_ref': self.name,
                'default_department_id': self.segment1.id,
                # Keep the normal Many2many default as well
                'default_contract_ids': [(6, 0, [self.id])],
                # Create project milestones from contract milestones
                'default_milestone_ids': [
                    (0, 0, {
                        'name': milestone.name,
                        'deadline': milestone.schedule_date,
                        'deliverable': ', '.join(
                            milestone.product_ids.mapped('display_name')
                        ),
                        'payment_amount': milestone.amount,
                    })
                    for milestone in self.payment_milestone_ids
                ],
            },
        }

    def action_view_linked_project(self):
        self.ensure_one()
        project = self.env['project.project'].search(
            [('contract_ids', 'in', self.id)], limit=1
        )
        if not project:
            return self.action_create_project()
        return {
            'type': 'ir.actions.act_window',
            'name': project.name,
            'res_model': 'project.project',
            'view_mode': 'form',
            'res_id': project.id,
            'target': 'current',
        }

    def _sync_project_from_po(self):
        """Push key PO fields onto the linked draft/pending project."""
        Project = self.env['project.project']
        for po in self:
            project = Project.search([
                ('contract_ids', 'in', po.id),
                ('state', 'not in', ['approved']),
            ], limit=1)
            if not project:
                continue
            sync_vals = {}
            if po.procurement_title:
                sync_vals['project_title'] = po.procurement_title
            if po.project_type:
                sync_vals['type_of_project'] = po.project_type
            if po.amount_total:
                sync_vals['final_project_cost'] = po.amount_total
            if po.date_order:
                sync_vals['opening_date'] = po.date_order.date()
            if po.date_planned:
                sync_vals['closing_date'] = po.date_planned.date()
            if sync_vals:
                project.sudo().write(sync_vals)

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        # Map all PO segments into the invoice
        vals.update({
            'segment1': self.segment1.id,
            'segment2': self.segment2.id,
            'segment3': self.segment3.id,
            'segment4': self.segment4.id,
            'segment5': self.segment5.id,
            'segment6': self.segment6.id,
            'segment7': self.segment7.id,
            'segment8': self.segment8.id,
            'segment9': self.segment9.id,
            'segment10': self.segment10.id,
        })
        return vals
    
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        user = self.env.user

        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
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
                # Not an Active Segment -> hide the column (matches bill/budget).
                node.attrib.pop("invisible", None)
                node.set("column_invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers.pop('invisible', None)
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            # Active Segment: remove any hardcoded invisibility so the column
            # always shows, regardless of which segment slot the database maps
            # the role to (fully config-driven).
            node.attrib.pop("invisible", None)
            node.attrib.pop("column_invisible", None)
            try:
                modifiers = json.loads(node.get('modifiers') or '{}')
            except Exception:
                modifiers = {}
            modifiers.pop('invisible', None)
            modifiers.pop('column_invisible', None)
            node.set('modifiers', json.dumps(modifiers))
            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        # tree_meta = res['views'].get('list')
        # if tree_meta and tree_meta.get('arch'):
        #     try:
        #         tree_arch = etree.fromstring(tree_meta['arch'].encode('utf-8'))
        #     except Exception:
        #         return res

        #     company = self.env.company

        #     for btn in tree_arch.xpath("//header/button"):
        #         btn_name = btn.get("name")

        #         if btn_name == "action_payment_validate_tier":
        #             if company.mass_validate_label:
        #                 btn.set("string", company.mass_validate_label)

        #         elif btn_name == "action_payment_reject_tier":
        #             if company.mass_reject_label:
        #                 btn.set("string", company.mass_reject_label)

        #     tree_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')

        return res
    
    def action_open_cancellation_wizard(self, action_type):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cancel Contract') if action_type == 'cancel' else _('Terminate Contract'),
            'res_model': 'purchase.order.cancellation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_purchase_order_id': self.id,
                'default_action_type': action_type,
            },
        }
        
  
	
    @api.model_create_multi
    def create(self, vals_list):
        seq_obj = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                segment1 = self.env['account.analytic.account'].browse(
                    vals.get('segment1')
                )
                draft_type = self.env['ir.config_parameter'].sudo().get_param(
                'tbip_purchase_extension.draft_reference_type',
                default='RFQ'
                        )
                org_code = segment1.code if segment1 else ' '
                seq = seq_obj.next_by_code(
                    'purchase.order.draft'
                )
                vals['name'] = (
                    f"{org_code}-"
                    f"{fields.Date.today().year}-"
                    f"{draft_type}-"
                    f"{seq}"
                )
        orders = super().create(vals_list)
        # Update Procurement Plan amounts
        # orders.mapped('order_line')._update_procurement_amounts()
        return orders  


    def _creation_message(self):
        self.ensure_one()

        message = super()._creation_message()

        ip_address = (
            request.httprequest.remote_addr
            if request and request.httprequest
            else 'N/A'
        )

        return (
            f"{message} by {self.env.user.name} "
            f"(Login: {self.env.user.login}) "
            f"from IP address {ip_address}."
        )


    def button_draft(self):
        res = super().button_draft()
        self.sub_status_id = False
        return res
    
    def button_confirm(self):
        for order in self:
            if order.state not in ['draft', 'sent', 'approved']:
                continue

            order.order_line._validate_analytic_distribution()
            order._add_supplier_to_product()

            if order._approval_allowed():
                order.button_approve()
            else:
                order.write({'state': 'to approve'})

            if order.partner_id not in order.message_partner_ids:
                order.message_subscribe([order.partner_id.id])

       
        for order in self:
            if order.name and order.name.startswith("RFQ"):
                order.name = self.env['ir.sequence'].next_by_code(
                    'purchase.order.po'
                ) or order.name

            for picking in order.picking_ids:
                picking.segment1 = order.segment1 or False
                picking.segment2 = order.segment2 or False
                picking.segment3 = order.segment3 or False
                picking.segment4 = order.segment4 or False
                picking.segment5 = order.segment5 or False
                picking.segment6 = order.segment6 or False
                picking.segment7 = order.segment7 or False
                picking.segment8 = order.segment8 or False
                picking.segment9 = order.segment9 or False
                picking.segment10 = order.segment10 or False

        module_installed = self.env['ir.module.module'].sudo().search([
            ('name', '=', 'tbip_budget_control'),
            ('state', '=', 'installed')
        ], limit=1)

        # if module_installed:
        #     self._update_encumbrance_from_po()

        self._sync_project_from_po()
        return True
    
    def _is_above_threshold(self, amount, threshold=None):
        """
        Compare the given amount with the configured threshold.
        The comparison is always done in the company currency
        using today's exchange rate.
        """
        self.ensure_one()
        if threshold is None:
            threshold = float(
                self.env["ir.config_parameter"].sudo().get_param(
                    "tbip_purchase_extension.threshold_limit",
                    default=0.0,
                )
            )
        amount_company = self._to_company_currency(amount)
        return abs(amount_company) > threshold

    # ------------------------------------------------------------------
    # Revision (tbip_revision) - runs only while an order is being revised.
    # tbip_revision archives the approved order, then copies it into a new
    # revision (-01). Nothing here runs in the normal PO / contract workflow.
    # ------------------------------------------------------------------
    def _revision_archive_field(self):
        if 'active' in self._fields:
            return 'active'
        if 'x_active' in self._fields:
            return 'x_active'
        return False

    def _revision_reverse_open_commitment(self):
        """Release everything the order still holds as commitment: each of its
        commitment items (the original commitment and the releases posted bills
        made) is reversed on its own date, so every budget period nets to zero
        for this order. Items already reversed are skipped. Bills, their
        obligations and payments are not touched; the revision recommits only
        what is not yet billed."""
        AnalyticLine = self.env['account.analytic.line'].sudo()
        plans = self.env['account.analytic.plan'].sudo().search([])
        for po in self:
            items = AnalyticLine.search([
                ('purchase_line_id', 'in', po.order_line.ids),
                ('is_encumbrance', '=', True),
                ('reversal_of_id', '=', False),
                ('reversal_ids', '=', False),
            ])
            currency = po.company_id.currency_id
            vals_list = []
            for item in items:
                if currency.is_zero(item.amount):
                    continue
                vals = {
                    'name': f'{item.name} (Revision Reversal)',
                    'amount': -item.amount,
                    'unit_amount': -item.unit_amount,
                    'ref': po.name,
                    'partner_id': item.partner_id.id,
                    'general_account_id': item.general_account_id.id,
                    'product_id': item.product_id.id,
                    'date': item.date,
                    'category': item.category,
                    'company_id': item.company_id.id,
                    'purchase_line_id': item.purchase_line_id.id,
                    'is_encumbrance': True,
                    'reversal_of_id': item.id,
                    'payment_milestone_id': False,
                    'encumbrance_tax_id': item.encumbrance_tax_id.id or False,
                }
                for plan in plans:
                    column = plan._column_name()
                    if column in item._fields:
                        vals[column] = item[column].id or False
                vals_list.append(vals)
            if vals_list:
                AnalyticLine.create(vals_list)

    def _revision_cancel_before_archive(self):
        """The approved order is being replaced by a revision: cancel it first
        so its open commitment is released and it no longer uses the APP
        balance; the revision recommits on approval."""
        for po in self.filtered(lambda o: o.state in ('purchase', 'done')):
            if po.document_type != 'contract':
                bills = po.invoice_ids.filtered(lambda m: m.state != 'cancel')
                receipts = po.picking_ids.filtered(lambda p: p.state == 'done')
                if bills or receipts:
                    raise UserError(_(
                        "Purchase Order %s cannot be revised: it already has vendor "
                        "bills or received goods.", po.name))
            po._revision_reverse_open_commitment()
            # Bypass the normal cancel in write(): the open commitment is
            # reversed above, the billed part must stay as it is.
            super(PurchaseOrderIfmis, po.sudo()).write({'state': 'cancel'})
            po.order_line.update_procurement_amounts()

    def _revision_previous_version(self):
        """For a revision (-01, -02...): the version it replaced - same base
        reference, cancelled, highest revision number below this one."""
        self.ensure_one()
        empty = self.browse()
        if 'x_unrevisioned_name' not in self._fields or not self.x_revision_number:
            return empty
        base = self.x_unrevisioned_name or self.name
        # x_active is the model's active field: the archived version is only
        # found with active_test off.
        candidates = self.with_context(active_test=False).search([
            '|', ('x_unrevisioned_name', '=', base), ('name', '=', base),
            ('id', '!=', self.id),
            ('state', '=', 'cancel'),
        ]).filtered(lambda o: (o.x_revision_number or 0) < self.x_revision_number)
        return candidates.sorted(lambda o: o.x_revision_number or 0, reverse=True)[:1]

    revision_sibling_count = fields.Integer(
        string='Revisions', compute='_compute_revision_sibling_count',
        help="Number of other versions of this order (revisions), archived "
             "ones included.")

    def _revision_family(self):
        """Every version of this order: same base reference, archived too."""
        self.ensure_one()
        if 'x_unrevisioned_name' not in self._fields:
            return self.browse()
        base = self.x_unrevisioned_name or self.name
        return self.with_context(active_test=False).search([
            '|', ('x_unrevisioned_name', '=', base), ('name', '=', base),
        ])

    def _compute_revision_sibling_count(self):
        for order in self:
            if not order.id or 'x_unrevisioned_name' not in order._fields:
                order.revision_sibling_count = 0
                continue
            order.revision_sibling_count = len(order._revision_family() - order)

    def action_view_revisions(self):
        self.ensure_one()
        family = self._revision_family()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Revisions of %s') % (self.x_unrevisioned_name or self.name),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', family.ids)],
            'context': {'active_test': False, 'create': False},
        }

    def _revision_check_restore(self):
        if 'x_current_revision_id' not in self._fields:
            return
        if self.filtered(lambda o: o.state == 'cancel' and o.x_current_revision_id):
            raise UserError(_(
                "A revised purchase order / contract cannot be restored: it was "
                "cancelled when its revision was created."))

    def write(self, vals):
        archive_field = self._revision_archive_field() if self else False
        if archive_field and archive_field in vals:
            if not vals[archive_field]:
                self._revision_cancel_before_archive()
            else:
                self._revision_check_restore()
        result = super().write(vals)
        sync_triggers = {
            'procurement_title',
            'project_type',
            'date_order',
            'date_planned'
        }
        active_sub_status = self.env['sub.status'].search([
            ('model_ids.model', '=', 'purchase.order'),
            ('status_type', '=', 'active'),
        ], limit=1)
        if sync_triggers & set(vals.keys()):
            self._sync_project_from_po()
        # PO Approved
        if (vals.get('state') == 'approved' and not self.env.context.get('skip_closure_reject')):
            for order in self.filtered(lambda o: o.sub_status_type not in CLOSURE_REQUESTS):
                if '-PO-' not in (order.name or ''):
                    order._generate_po_reference()
                order._create_analytic_lines()
                order.sudo().write({'sub_status_id': active_sub_status.id if active_sub_status else ''}) 
                order.button_confirm()   
                   
        

        # PO Cancelled
        elif vals.get('state') == 'cancel':
            for order in self:
                order._reverse_encumbrance_from_po()
                if {'currency_id', 'date_order'} & set(vals):
                    self.mapped('order_line').update_procurement_amounts()                     
        return result
    
    def _generate_po_reference(self):
        self.ensure_one()
        final_type = self.env['ir.config_parameter'].sudo().get_param(
                    'tbip_purchase_extension.final_reference_type',
                    default='PO')   
        rfq_seq = self.name.split('-')[-1]
        self.name = (
            f"{self.segment1.code}-"
            f"{fields.Date.today().year}-"
            f"{final_type}-"
            f"{rfq_seq}"
        )

   
    def action_generate_po_lines(self):
        self.ensure_one()

        po_lines = []

        for procurement_line in self.procurement_line_ids:
            plan_line = procurement_line.procurement_plan_line_id

            for product_detail in plan_line.product_detail_ids:

                for segment in product_detail.segment_detail_ids:

                    po_lines.append((0, 0, {
                        'product_id': product_detail.product_id.id,
                        'name': product_detail.product_id.display_name,
                        'product_qty': segment.lots,
                        'price_unit': segment.est_unit_price,
                        'date_planned': fields.Datetime.now(),
                    }))

        self.order_line = [(5, 0, 0)] + po_lines
         
         
    def action_terminate_contract(self):
        sub_status = self.env["sub.status"].search(
            [
                ("model_ids.model", "=", "purchase.order"),
                ("status_type", "=", "request_terminate"),
            ],
            limit=1,
        )
        if not sub_status:
            raise UserError(_("Sub status '%s' is not configured for Purchase Orders.") % sub_status.status_type)
        self.sub_status_id = sub_status.id
        self.restart_validation()
        self.request_validation()
     


    # def button_cancel(self):
    #     """When cancelling PO, release encumbrance."""
    #     res = super(PurchaseOrderIfmis, self).button_cancel()
    #     module_installed = self.env['ir.module.module'].sudo().search([
    #         ('name', '=', 'tbip_budget_control'),
    #         ('state', '=', 'installed')
    #     ], limit=1)

        # if module_installed:
        #     self._reverse_encumbrance_from_po()
        # return res
    
    def button_cancel(self):
        self.ensure_one()
        # Standard cancellation
        res = super(PurchaseOrderIfmis, self).button_cancel()
        sub_status = self.env["sub.status"].search(
            [
                ("model_ids.model", "=", "purchase.order"),
                ("status_type", "=", "request_cancel"),
            ],
            limit=1,
        )
        if not sub_status:
            raise UserError(_("Sub status '%s' is not configured for Purchase Orders.") % sub_status.status_type)
        self.sub_status_id = sub_status.id
        self.restart_validation()
        self.request_validation()
        return res
    
    # ------------------------------------------------------------------
    # Cancel a draft that was never submitted. button_cancel() above sends
    # every cancellation through Request Cancel approval, which runs the
    # submit checks (payment milestones, minimum amount, documents) and has
    # nothing to approve on a draft - so a draft could be neither cancelled
    # nor deleted. Submitted / approved orders keep the approval flow.
    # ------------------------------------------------------------------
    can_cancel_draft = fields.Boolean(compute='_compute_can_cancel_draft')

    # review_ids comes from the tier validation module, which this module
    # does not depend on, so it is read defensively and not listed here.
    @api.depends('state')
    def _compute_can_cancel_draft(self):
        for order in self:
            order.can_cancel_draft = order._is_unsubmitted_draft()

    def _is_unsubmitted_draft(self):
        self.ensure_one()
        reviews = self.review_ids if 'review_ids' in self._fields else []
        return self.state == 'draft' and not reviews

    def action_cancel_draft(self):
        for order in self:
            if not order._is_unsubmitted_draft():
                raise UserError(_(
                    "%s has been submitted for approval. Use the cancellation "
                    "request instead.", order.name))
        # Standard purchase cancellation only, without the approval request.
        super(PurchaseOrderIfmis, self).button_cancel()
        cancel_status = self.env["sub.status"].search([
            ("model_ids.model", "=", "purchase.order"),
            ("status_type", "=", "cancel"),
        ], limit=1)
        for order in self:
            if cancel_status:
                order.sub_status_id = cancel_status.id
            order.message_post(body=_("Draft cancelled (it was never submitted for approval)."))
        return True

    # The auth document guard (tbip_base) refuses to delete documents of a
    # cancelled record, so a cancelled order could never be deleted. When the
    # whole order is being deleted (Odoo only allows that once it is
    # cancelled), its documents go with it. Deleting a single document from a
    # cancelled order stays blocked.
    @property
    def _document_record_deletable_states(self):
        states = ["draft", "rejected", "returned"]
        if self.env.context.get("purchase_order_unlink"):
            states.append("cancel")
        return states

    def unlink(self):
        return super(PurchaseOrderIfmis, self.with_context(purchase_order_unlink=True)).unlink()

    def _reverse_encumbrance_from_po(self):
        """Reverse PO encumbrance base and tax analytic lines.

        Reversal date:
            - multi-year: schedule_date of the line's payment milestone
            - otherwise : the PO start_date
        """
        AnalyticLine = self.env['account.analytic.line']

        # Resolve the analytic plan columns once, not once per line.
        plan_columns = [
            column
            for column in (p._column_name() for p in self.env['account.analytic.plan'].search([]))
            if column in AnalyticLine._fields
        ]

        for po in self:
            multi_year = po.project_type == 'multi_year'
            milestones = po.payment_milestone_ids
            order_lines = po.order_line

            originals = AnalyticLine.search([
                '|',
                ('purchase_line_id', 'in', order_lines.ids),
                ('payment_milestone_id', 'in', milestones.ids),
                ('is_encumbrance', '=', True),
                ('reversal_of_id', '=', False),
                ('reversal_ids', '=', False),
            ])

            # Pointer lines (covers base lines created before they carried
            # payment_milestone_id).
            pointer_lines = milestones.mapped('analytic_line_id') | order_lines.mapped('analytic_line_id')
            originals |= pointer_lines.filtered(
                lambda l: l.is_encumbrance and not l.reversal_of_id and not l.reversal_ids
            )

            if not originals:
                milestones.write({'analytic_line_id': False})
                order_lines.write({'analytic_line_id': False})
                continue

            # Built BEFORE pointers are cleared.
            pointer_date = {
                ms.analytic_line_id.id: ms.schedule_date
                for ms in milestones
                if ms.analytic_line_id and ms.schedule_date
            }
            # creation sets ref=milestone.name on both base and tax lines
            date_by_milestone_name = {
                ms.name: ms.schedule_date
                for ms in milestones
                if ms.name and ms.schedule_date
            }

            reversal_vals = []
            for line in originals:
                if multi_year:
                    rev_date = (pointer_date.get(line.id)              # old base lines via pointer
                        or date_by_milestone_name.get(line.ref)   # fallback via milestone name
                        or line.date                              # original was dated with schedule_date
                    )
                else:
                    rev_date = po.start_date or line.date

                vals = {
                    'name': f'{line.name} (Reversal)',
                    'amount': -line.amount,
                    'unit_amount': -line.unit_amount,
                    'ref': po.name,
                    'partner_id': line.partner_id.id,
                    'general_account_id': line.general_account_id.id,
                    'product_id': line.product_id.id,
                    'date': rev_date,
                    'category': line.category,
                    'company_id': line.company_id.id,
                    'purchase_line_id': line.purchase_line_id.id,
                    'is_encumbrance': True,
                    'reversal_of_id': line.id,
                    'payment_milestone_id': False,
                    'encumbrance_tax_id': False,
                }
                # Copy all analytic dimensions.
                for column in plan_columns:
                    value = line[column]
                    vals[column] = value.id if value else False

                reversal_vals.append(vals)

            AnalyticLine.create(reversal_vals)

            # Clear base-line pointers after a successful reversal.
            milestones.write({'analytic_line_id': False})
            order_lines.write({'analytic_line_id': False})



    

class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    # Fields a revision copy must not carry over: the revision is a new order,
    # not yet received, billed or committed. tbip_revision force-copies every
    # stored field of a configured line field; a normal create never sends
    # invoiced / received quantities, so their presence marks such a copy.
    # move_ids: copying the receipt stock moves is what raised "programming
    # error setting product_qty instead of product_uom_qty".
    _REVISION_SKIP_FIELDS = (
        'qty_received', 'qty_received_manual', 'qty_invoiced', 'qty_to_invoice',
        'invoice_lines', 'move_ids', 'move_dest_ids', 'analytic_line_id',
        'budget_line_id', 'budget_balance', 'product_uom_qty',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'qty_invoiced' in vals or 'qty_received' in vals:
                for fname in self._REVISION_SKIP_FIELDS:
                    vals.pop(fname, None)
        return super().create(vals_list)

    procurement_plan_line_id = fields.Many2one(
    'procurement.plan.line', string="Procurement Line", tracking=True)
    is_justified = fields.Boolean(default=False)
    segment1 = fields.Many2one('account.analytic.account', tracking=True)
    segment2 = fields.Many2one('account.analytic.account', tracking=True)
    segment3 = fields.Many2one('account.analytic.account', tracking=True)
    segment4 = fields.Many2one('account.analytic.account', tracking=True)
    segment5 = fields.Many2one('account.analytic.account', tracking=True)
    segment6 = fields.Many2one('account.analytic.account', tracking=True)
    segment7 = fields.Many2one('account.analytic.account', tracking=True)
    segment8 = fields.Many2one('account.analytic.account', tracking=True)
    segment9 = fields.Many2one('account.analytic.account', tracking=True)
    segment10 = fields.Many2one('account.analytic.account', tracking=True)
    analytic_line_id = fields.Many2one(
        'account.analytic.line',
        string="Analytic Item",
        copy=False,
        readonly=True,
    )
    budget_code_id = fields.Many2one('account.account', string="Budget Code", tracking=True)
    budget_line_id = fields.Many2one(
        "budget.lines",
        string="Budget Line",
        compute="_compute_budget_balance",
        store=True,
    )
    date_from = fields.Date("Date From")
    date_to = fields.Date("Date To")
    
    budget_balance = fields.Monetary(
        string="Budget Balance",
        currency_field="company_currency_id",
        compute="_compute_budget_balance",
        store=True,
        tracking=True
    )

    fiscal_year = fields.Many2one('account.fiscal.year', string="Fiscal Year", tracking=True)
    allowed_product_ids = fields.Many2many(
    "product.product",
    compute="_compute_allowed_products",
    )
    company_currency_id = fields.Many2one(
    related='company_id.currency_id', string='Company Currency')
    price_subtotal_company = fields.Monetary(
        string='Subtotal (Company Currency)', compute='_compute_company_amounts',
        store=True, currency_field='company_currency_id')
    price_total_company = fields.Monetary(
        string='Total (Company Currency)', compute='_compute_company_amounts',
        store=True, currency_field='company_currency_id')
    
    conversion_rate = fields.Float(
    string="Conversion Rate", compute="_compute_currency_conversion",
    digits=(16, 6), store=True, tracking=True)      
    converted_subtotal = fields.Monetary(
        string="Converted Amount",
        compute="_compute_currency_conversion",
        currency_field="company_currency_id",
        store=True,
    )
    converted_total = fields.Monetary(
    string="Converted Total",
    currency_field="company_currency_id",
    compute="_compute_currency_conversion",
    store=True,
    )

    @api.depends("price_subtotal", "price_total", "company_id",
                "order_id.currency_id", "order_id.date_order")
    def _compute_currency_conversion(self):
        for line in self:
            order = line.order_id
            if not order:
                line.conversion_rate = 1.0
                line.converted_subtotal = line.price_subtotal
                line.converted_total = line.price_total
                continue
            line.conversion_rate = order._get_company_rate()
            line.converted_subtotal = order._to_company_currency(line.price_subtotal)
            line.converted_total = order._to_company_currency(line.price_total)

    @api.depends('price_subtotal', 'price_total', 'order_id.currency_id', 'order_id.date_order')
    def _compute_company_amounts(self):
        for line in self:
            order = line.order_id
            line.price_subtotal_company = (
                order._to_company_currency(line.price_subtotal) if order else line.price_subtotal)
            line.price_total_company = (
                order._to_company_currency(line.price_total) if order else line.price_total)

    @api.depends("procurement_plan_line_id")
    def _compute_allowed_products(self):
        Product = self.env["product.product"]
        for line in self:
            allowed_products = Product.browse()
            plan_line = line.procurement_plan_line_id
            if not plan_line:
                line.allowed_product_ids = Product.search([("purchase_ok", "=", True)])
                continue
            # Priority 1: Products from Product Details
            if plan_line.product_detail_ids:
                allowed_products = plan_line.product_detail_ids.mapped("product_id")
            else:
                domain = [("purchase_ok", "=", True)]
                if plan_line.category:
                    domain.append(("type", "=", plan_line.category))
                if plan_line.categ_id:
                    domain.append(("categ_id", "=", plan_line.categ_id.id))
                allowed_products = Product.search(domain)
            line.allowed_product_ids = allowed_products

    @api.depends(
        'segment1',
        'segment2',
        'segment3',
        'segment4',
        'segment5',
        'segment6',
        'segment7',
        'segment8',
        'segment9',
        'segment10',
    )
    def _compute_analytic_distribution(self):
        for line in self:
            ids = []
            for i in range(1, 11):
                seg_field = f"segment{i}"
                seg_value = getattr(line, seg_field, False)
                print(seg_value, "SEG")
                if seg_value:
                    ids.append(str(seg_value.id))

            key = ",".join(ids)
            line.analytic_distribution = {key: 100} if key else {}

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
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
                # Not an Active Segment -> hide the column (matches bill/budget).
                node.attrib.pop("invisible", None)
                node.set("column_invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers.pop('invisible', None)
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            # Active Segment: remove any hardcoded invisibility so the column
            # always shows, regardless of which segment slot the database maps
            # the role to (fully config-driven).
            node.attrib.pop("invisible", None)
            node.attrib.pop("column_invisible", None)
            try:
                modifiers = json.loads(node.get('modifiers') or '{}')
            except Exception:
                modifiers = {}
            modifiers.pop('invisible', None)
            modifiers.pop('column_invisible', None)
            node.set('modifiers', json.dumps(modifiers))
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

    # @api.constrains("budget_balance", "price_subtotal", "budget_line_id")
    # def _check_budget_balance(self):
    #     if self.env.registry._init:
    #         return
    #     for line in self:

    #         if line.display_type:
    #             continue

    #         # No applicable budget line
    #         if not line.budget_line_id:
    #             continue

    #         if line.budget_balance < line.price_subtotal:
    #             raise ValidationError(_(
    #                 "Insufficient budget balance.\n\n"
    #                 "Product: %(product)s\n"
    #                 "Budget Line: %(budget)s\n"
    #                 "Budget Balance: %(balance).2f\n"
    #                 "Required Amount: %(amount).2f"
    #             ) % {
    #                 "product": line.product_id.display_name,
    #                 "budget": line.budget_line_id.display_name,
    #                 "balance": line.budget_balance,
    #                 "amount": line.price_subtotal,
    #             }) 
    # @api.constrains("budget_balance", "price_subtotal_company", "budget_line_id")
    # def _check_budget_balance(self):
    #     if self.env.registry._init:
    #         return
    #     for line in self:
    #         if line.display_type or not line.budget_line_id:
    #             continue
    #         cur = line.company_currency_id
    #         if float_compare(line.budget_balance, line.price_subtotal_company,
    #                         precision_rounding=cur.rounding) < 0:
    #             raise ValidationError(_(
    #                 "Insufficient budget balance.\n\n"
    #                 "Product: %(product)s\n"
    #                 "Budget Line: %(budget)s\n"
    #                 "Budget Balance: %(balance).2f %(cur)s\n"
    #                 "Required Amount: %(amount).2f %(cur)s"
    #             ) % {
    #                 "product": line.product_id.display_name,
    #                 "budget": line.budget_line_id.display_name,
    #                 "balance": line.budget_balance,
    #                 "amount": line.price_subtotal_company,
    #                 "cur": cur.name,
    #             })        
            
    @api.onchange('procurement_plan_line_id', 'product_id')
    def _onchange_procurement_plan_line_product(self):
        seg_fields = ['segment%d' % i for i in range(1, 11)]
        for line in self:
            # Clear all segments + budget code first
            for f in seg_fields:
                line[f] = False
            line.budget_code_id = False

            plan_line = line.procurement_plan_line_id
            if not plan_line:
                continue

            # Source of the segment values: the matching product detail (L2) when a
            # product is chosen and matches; otherwise the plan line itself (L1).
            source = plan_line
            if line.product_id:
                pd = plan_line.product_detail_ids.filtered(
                    lambda p: p.product_id == line.product_id
                )[:1]
                if pd:
                    source = pd

            # Copy ALL segments (slot-agnostic) so every configured role - including
            # Source of Fund on whatever slot the database uses - is populated.
            for f in seg_fields:
                if f in source._fields:
                    line[f] = source[f].id if source[f] else False
            line.budget_code_id = source.budget_code_id.id if source.budget_code_id else False

    def _configured_segment_plans(self):
        """Company's configured project segment plans (Settings -> Capital Projects).
        Each carries its .segments slot and .default_applicability
        (Mandatory / Optional / Unavailable)."""
        c = self.company_id or self.env.company
        # getattr: these settings fields are defined in tbip_project, which loads
        # after this module - so they may be absent during upgrade/init.
        names = ('project_org_plan_id', 'project_funding_plan_id', 'project_geo_plan_id',
                 'project_programme_plan_id', 'project_analytic_plan_id')
        plans = [getattr(c, n, False) for n in names]
        return [p for p in plans if p and p.segments]


    # @api.depends(
    #     'budget_code_id',
    #     'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    #     'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
    #     'procurement_plan_line_id',
    #     'order_id.start_date',
    #     'order_id.date_order',
    # )
    # def _compute_budget_balance(self):
    #     BudgetLine = self.env['budget.lines']

    #     for line in self:
    #         line.budget_line_id = False
    #         line.budget_balance = 0.0

    #         company = line.company_id

    #         ############################################################
    #         # Budget Control Enabled?
    #         ############################################################
    #         if not company.enable_budget_control:
    #             continue

    #         control_level = company.control_level
    #         if not control_level:
    #             continue

    #         if not line.budget_code_id:
    #             continue

    #         account = line.budget_code_id

    #         ############################################################
    #         # Budget Period
    #         ############################################################
    #         start_date = False
    #         end_date = False

    #         if line.order_id:
    #             start_date = fields.Date.to_date(line.order_id.start_date)
    #             end_date = fields.Date.to_date(line.order_id.end_date)

    #         ############################################################
    #         # Base Domain
    #         ############################################################
    #         domain = [
    #             ('budget_id.state', '=', 'approved'),
    #         ]

    #         if start_date:
    #             domain.extend([
    #                 ('date_from', '<=', start_date),
    #             ])

    #         ############################################################
    #         # Budget Control Level
    #         ############################################################
    #         if control_level == 'group':
    #             if not account.chapter_group_id:
    #                 continue

    #             domain.append((
    #                 'account_chapter_id',
    #                 '=',
    #                 account.chapter_group_id.id,
    #             ))

    #         elif control_level == 'sub_group':
    #             if not account.account_chapter_id:
    #                 continue

    #             domain.append((
    #                 'account_sub_chapter_id',
    #                 '=',
    #                 account.account_chapter_id.id,
    #             ))

    #         else:
    #             domain.append((
    #                 'account_id',
    #                 '=',
    #                 account.id,
    #             ))

    #         ############################################################
    #         # Search Candidate Budget Lines
    #         ############################################################
    #         candidates = BudgetLine.search(domain)

    #         budget_line = False
    #         total_balance = 0.0

    #         ############################################################
    #         # Match segments (config-driven) + budget code, EXACTLY.
    #         # Segments come from the company's configured project plans
    #         # (Settings -> Capital Projects). A plan set to Mandatory
    #         # (Default Applicability) must be filled on the line. Exact match:
    #         # a segment set on the PO must equal the budget line's, and a segment
    #         # blank on the PO must also be blank on the budget line.
    #         ############################################################
    #         plans = line._configured_segment_plans()

    #         # Mandatory Active Segment not filled -> cannot check budget.
    #         if any(p.default_applicability == 'mandatory' and not line[p.segments]
    #                for p in plans):
    #             continue

    #         # Exact match over ALL segment slots (1-10): a segment set on the PO
    #         # must equal the budget line's, and a segment blank on the PO must
    #         # also be blank on the budget line. Inactive segments are blank on
    #         # both, so they never break the match.
    #         seg_fields = ['segment%d' % i for i in range(1, 11)]
    #         for candidate in candidates:
    #             if all(line[f].id == candidate[f].id for f in seg_fields):
    #                 if not budget_line:
    #                     budget_line = candidate
    #                 total_balance += candidate.balance

    #         line.budget_line_id = budget_line
    #         line.budget_balance = total_balance
    def _match_budget(self, index_cache=None):
        """Match this line against allocated budget with org + account
        hierarchy. Returns None when no budget check applies, else a dict."""
        self.ensure_one()
        company = self.company_id
        control_level = company.control_level
        if not company.enable_budget_control or not control_level:
            return None
        account = self.budget_code_id
        if not account:
            return None

        # Mandatory active segment not filled -> cannot check budget.
        plans = self._configured_segment_plans()
        if any(p.default_applicability == 'mandatory' and not self[p.segments]
               for p in plans):
            return None

        if control_level == 'group':
            account_key = account.chapter_group_id.id
        elif control_level == 'sub_group':
            account_key = account.account_chapter_id.id
        else:
            account_key = account.id
        if not account_key:
            return None

        order = self.order_id
        budget_date = (
            fields.Date.to_date(order.start_date)
            or fields.Date.to_date(order.date_order)
            or fields.Date.context_today(self)
        )
        analytic_ids = frozenset(
            self[f'segment{i}'].id for i in range(1, 11) if self[f'segment{i}']
        )

        Move = self.env['account.move']          # reuse its helpers
        cache = index_cache if index_cache is not None else {}
        key = (budget_date, control_level)
        if key not in cache:
            budget_lines = self.env['budget.lines'].search([
                ('date_from', '<=', budget_date),
                ('date_to', '>=', budget_date),
                ('budget_id.state', '=', 'approved'),
            ])
            cache[key] = Move._index_budget_lines(
                budget_lines, LEVEL_FIELD.get(control_level, 'account_id'))

        lines, _org, _acc = Move._find_matching_budget_lines(
            cache[key], control_level, account, account_key, analytic_ids,
        )
        return {'lines': lines, 'date': budget_date, 'account': account}

    @api.depends(
        'budget_code_id',
        'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
        'segment6', 'segment7', 'segment8', 'segment9', 'segment10',
        'procurement_plan_line_id',
        'order_id.start_date',
        'order_id.date_order',
    )
    def _compute_budget_balance(self):
        index_cache = {}
        for line in self:
            line.budget_line_id = False
            line.budget_balance = 0.0
            info = line._match_budget(index_cache)
            if info and info['lines']:
                line.budget_line_id = info['lines'][:1]
                line.budget_balance = sum(info['lines'].mapped('balance'))

    @api.constrains("budget_balance", "price_subtotal_company", "budget_line_id")
    def _check_budget_balance(self):
        if self.env.registry._init:
            return
        for line in self:
            order = line.order_id
            if line.display_type or not order or order.document_type == 'contract':
                continue

            ############################################################
            # Budget Control Enabled?
            ############################################################
            company = line.company_id
            if not company.enable_budget_control:
                continue

            info = line._match_budget()
            if not info:
                continue            # no control level / no budget code / mandatory segment missing

            lines = info['lines']
            if not lines:
                raise ValidationError(_(
                    "No matching budget line found.\n\n"
                    "Product: %(product)s\n"
                    "Budget Code: %(account)s\n"
                    "Budget Date: %(date)s"
                ) % {
                    "product": line.product_id.display_name,
                    "account": info['account'].display_name,
                    "date": info['date'],
                })

            balance = sum(lines.mapped('balance'))
            # all lines of this order that hit the same budget line count together
            siblings = order.order_line.filtered(
                lambda l: not l.display_type and l.budget_line_id == lines[:1])
            required = sum(siblings.mapped('price_subtotal_company')) \
                or line.price_subtotal_company

            cur = line.company_currency_id
            if float_compare(balance, required, precision_rounding=cur.rounding) < 0:
                raise ValidationError(_(
                    "Insufficient budget balance.\n\n"
                    "Product: %(product)s\n"
                    "Budget Line: %(budget)s\n"
                    "Budget Balance: %(balance).2f %(cur)s\n"
                    "Required Amount: %(amount).2f %(cur)s"
                ) % {
                    "product": line.product_id.display_name,
                    "budget": lines[:1].display_name,
                    "balance": balance,
                    "amount": required,
                    "cur": cur.name,
                })

    def update_procurement_amounts(self, plan_lines=None):
        if plan_lines is None:
            plan_lines = self.mapped('procurement_plan_line_id')
        if not plan_lines:
            return
        PurchaseLine = self.env['purchase.order.line']
        for plan_line in plan_lines:
            po_lines = PurchaseLine.search([
                ('procurement_plan_line_id', '=', plan_line.id),
                ('order_id.state', '!=', 'cancel'),
            ])
            purchase_amount = sum(po_lines.mapped('price_total_company'))
            plan_line.write({
                'po_amount': purchase_amount,
                'remaining_balance': plan_line.estimated_amounts - purchase_amount,
            })


    # def _sync_analytic_line(self):
    #     AnalyticLine = self.env['account.analytic.line']

    #     for line in self:
    #         # Don't create until all mandatory data exists
    #         if not (
    #             line.product_id
    #             and line.procurement_plan_line_id
    #             and line.segment1
    #         ):
    #             if line.analytic_line_id:
    #                 line.analytic_line_id.unlink()
    #                 line.analytic_line_id = False
    #             continue

    #         vals = {
    #             'name': line.order_id.name,
    #             'x_plan2_id': line.segment1.id,
    #             'product_id': line.product_id.id,
    #             'account_id': line.segment6.id,
    #             'x_plan4_id': line.segment3.id,
    #             'x_plan5_id': line.segment4.id,
    #             'x_plan6_id': line.segment5.id,
    #             'is_encumbrance': True,
    #             # add segment2...segment10 custom fields
    #         }

    #         if line.analytic_line_id:
    #             line.analytic_line_id.write(vals)
    #         else:
    #             analytic = AnalyticLine.create(vals)
    #             line.analytic_line_id = analytic.id 

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.update_procurement_amounts()
        return lines

    def write(self, vals):
        res = super().write(vals)

        tracked_fields = {
            'price_unit',
            'product_qty',
            'procurement_plan_line_id',
        }
        if tracked_fields & set(vals.keys()):
            self.update_procurement_amounts()
        return res

    
    def unlink(self):
        plan_lines = self.mapped('procurement_plan_line_id')
        self.mapped('analytic_line_id').unlink()

        res = super().unlink()

        if plan_lines:
            self.env['purchase.order.line'].update_procurement_amounts(plan_lines)

        return res             

    def action_open_tolerance_justification(self):
        self.ensure_one()
        plan_line = self.procurement_plan_line_id
        if not plan_line:
            raise ValidationError(_("Please select Procurement Line."))
        tolerance = float(
            self.env["ir.config_parameter"].sudo().get_param(
                "tbip_purchase_extension.purchase_tolerance_limit", 0
            )
        )
        estimate = plan_line.estimated_amounts
        allowed = estimate + (estimate * tolerance / 100)
        segment = plan_line.product_detail_ids.mapped(
            'segment_detail_ids'
        ).filtered(
            lambda s: s.product_detail_id.product_id == self.product_id
        )[:1]
        allowed_qty = sum(segment.mapped('lots'))
        allowed_price = max(segment.mapped('est_unit_price') or [0.0])


        return {
            'type': 'ir.actions.act_window',
            'name': _('Tolerance Justification'),
            'res_model': 'purchase.tolerance.justification',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_purchase_id': self.order_id.id,
                'default_purchase_line_id': self.id,
                'default_procurement_plan_line_id': plan_line.id,
                'default_product_id': self.product_id.id,
                'default_estimated_qty': allowed_qty,
                'default_estimated_unit_price': allowed_price,    
                'default_requested_qty': self.product_qty,
                # 'default_requested_unit_price': self.price_unit,
                'default_requested_unit_price': self.order_id._to_company_currency(self.price_unit),
                'default_estimated_amount': estimate,
                'default_allowed_amount': allowed,
            }
        }        

class PurchaseOrderProcurementLine(models.Model):
    _name = 'purchase.order.procurement.line'

    purchase_id = fields.Many2one(
        'purchase.order',
        required=True,
        ondelete='cascade'
    )

    procurement_plan_line_id = fields.Many2one(
        'procurement.plan.line',
        string='Procurement Plan Line',
        tracking=True
    )

    project_segment_id = fields.Many2one(
        'account.analytic.account', string="Project",
        compute='_compute_project_segment', store=False,
        help="The plan line's Project segment, taken from the company's configured "
             "Project analytic plan (Settings -> Capital Projects), not a fixed slot.")

    @api.depends('procurement_plan_line_id')
    def _compute_project_segment(self):
        # getattr: the project settings fields live on tbip_project, which loads
        # after this module - so they may be absent during upgrade/init.
        proj_plan = getattr(self.env.company, 'project_analytic_plan_id', False)
        slot = proj_plan.segments if proj_plan else None
        for rec in self:
            pl = rec.procurement_plan_line_id
            rec.project_segment_id = pl[slot] if (slot and pl and slot in pl._fields) else False

    budget_code_id = fields.Many2one(
        'account.account',
        related="procurement_plan_line_id.budget_code_id",
        tracking=True
    )

    description = fields.Text(readonly=True, related="procurement_plan_line_id.description")
    currency_id = fields.Many2one("res.currency", string="Currency",
                    default=lambda self: self.env.company.currency_id.id)
    estimate_amounts = fields.Monetary(readonly=True, currency_field="currency_id", related="procurement_plan_line_id.estimated_amounts", tracking=True)
    remaining_balance = fields.Monetary(related="procurement_plan_line_id.remaining_balance", tracking=True)
    approved_budget = fields.Monetary(string="Approved Budget", readonly=True, currency_field="currency_id")

    @api.constrains('procurement_plan_line_id')
    def _check_duplicate_line(self):
        for rec in self:
            duplicate = self.search([
                ('purchase_id', '=', rec.purchase_id.id),
                ('procurement_plan_line_id', '=', rec.procurement_plan_line_id.id),
                ('id', '!=', rec.id),
            ], limit=1)

            if duplicate:
                raise ValidationError(
                    _("This procurement plan line is already selected.")
                )