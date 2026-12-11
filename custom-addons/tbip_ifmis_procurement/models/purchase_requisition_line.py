from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import date

class PORequisitionLine(models.Model):
    _name = "po.requisition.line"
    _description = "PO Requisition Line"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    requistion_number = fields.Char(string="Sequence")
    product_id = fields.Many2one(
        'product.product',
        string="Product",
        required=True,tracking=True,
        domain=[('purchase_ok', '=', True)]
    )
    name = fields.Char(
        string="Description",
        required=True
    )
    product_qty = fields.Float(
        string="Quantity",
        tracking=True,
        required=True,
        default=1.0
    )
    product_uom_id = fields.Many2one(
        'uom.uom',
        string="Unit of Measure",
        required=True
    )
    price_unit = fields.Monetary(
        string="Est. Unit Price",
        tracking=True,
        currency_field='currency_id'
    )
    price_subtotal = fields.Monetary(string="Est. Amount", compute="_compute_subtotal", currency_field="currency_id")
    budget_account_id = fields.Many2one(
        'account.account',
        string="Budget Account",
        tracking=True
    )
    budget_account_ids = fields.Many2one(
        'budget.lines',
        string="Budget Lines",
        tracking=True
    )
    date_planned = fields.Date(
        string="Delivery Date"
    )
    requisition_id = fields.Many2one('po.requisition', string="Rel")
    currency_id = fields.Many2one(
        related='requisition_id.currency_id',
        store=True,
        readonly=True
    )
    suggested_vendor_id = fields.Many2one("res.partner", string="Suggested Vendor", domain="[('supplier_rank', '>', 0)]")
    suggested_vendor_ids = fields.Many2many(
    'res.partner',
    'po_requistion_res_partner_rel',
    'requistion_id', 'partner_id',
    string="Suggested Vendors",
    help="Suggested vendors")
    item_specificiation = fields.Html(string="Specification")
    notes_to_buyers = fields.Html(string="To Buyers")
    notes_to_approvers = fields.Char(string="To Approvers")
    notes_to_receivers = fields.Char(string="To Receivers")
    destination_organisation = fields.Char("Destinations")
    destination_organisation_id = fields.Many2one('stock.warehouse',string="Destination")
    attachment = fields.Binary(string="Attachment")
    attachment_filename = fields.Char("Filename")
    organisation_id = fields.Many2one('account.analytic.account',string="Organisation")
    program_id = fields.Many2one('account.analytic.account',string="Program")
    location_id = fields.Many2one('account.analytic.account',string="Location")
    source_of_fund_id = fields.Many2one('account.analytic.account',string="Source Of Fund")
    project_id = fields.Many2one('account.analytic.account',string="Project")
    product_type = fields.Selection(
        selection=[
            ('consu', 'Goods'),
            ('service', 'Service'),
            ('works', 'Works'),
        ],
        string="Product Types"
    )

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
    
    @api.constrains('date_planned')
    def check_delivery_date_not_past(self):
        for record in self:
            if record.date_planned and record.date_planned < date.today():
                raise ValidationError(_("Delivery Date cannot be in the past."))
            
    def action_open_line(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }
    # @api.onchange("product_qty", "price_unit", "budget_account_ids")
    # def _onchange_budget_amount(self):
    #     for line in self:
    #         if (
    #             line.requisition_id
    #             and line.requisition_id.budget_disabled_flag is True
    #             and line.budget_account_ids
    #         ):
    #             available_budget = line.budget_account_ids.planned_amount - line.budget_account_ids.practical_amount
    #             if line.price_subtotal > available_budget:
    #                 warning = {
    #                     "title": _("Budget Exceeded"),
    #                     "message": _("The subtotal (%s) exceeds the available budget (%s) for the selected budget account.") % (
    #                         line.price_subtotal, available_budget
    #                     ),
    #                 }
    #                 return {"warning": warning}


    # @api.onchange("organisation_id", "program_id", "location_id", "source_of_fund_id", "project_id", "requisition_id", "product_id")
    # def _onchange_budget_account(self):
    #     for line in self:
    #         if line.requisition_id.budget_disabled_flag == False:
    #             effective_date = line.requisition_id.effective_date
    #             # reset if missing date
    #             if not effective_date:
    #                 line.budget_account_ids = False
    #                 continue
    #
    #             domain = []
    #             if line.organisation_id:
    #                 domain.append(("organisation_id", "=", line.organisation_id.id))
    #             if line.program_id:
    #                 domain.append(("program_id", "=", line.program_id.id))
    #             if line.location_id:
    #                 domain.append(("location_id", "=", line.location_id.id))
    #             if line.source_of_fund_id:
    #                 domain.append(("source_of_fund_id", "=", line.source_of_fund_id.id))
    #             if line.project_id:
    #                 domain.append(("analytic_account_id", "=", line.project_id.id))
    #             domain.append(("date_from", "<=", effective_date))
    #             domain.append(("date_to", ">=", effective_date))
    #
    #             expense_account = line.product_id.property_account_expense_id.id if line.product_id and line.product_id.property_account_expense_id else False
    #             if expense_account:
    #                 domain.append(("general_budget_id.account_ids", "in", [expense_account]))
    #
    #             budget_line = self.env["crossovered.budget.lines"].search(domain, limit=1)
    #             line.budget_account_ids = budget_line if budget_line else False

                
    # @api.model
    # def create(self, vals):
    #     seq = self.env['ir.sequence'].next_by_code('ifmis.po.requisition.line')
    #     if vals.get("requistion_number", "/") in ("/", False) and seq:
    #         vals['requistion_number'] = seq
    #     res = super(PurchaseRequisitionLine, self).create(vals)
    #     return res

    @api.depends("price_unit", "product_qty")
    def _compute_subtotal(self):
        for line in self:
            line.price_subtotal = line.price_unit * line.product_qty
            
    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.product_uom_id = self.product_id.uom_id
            self.price_unit = self.product_id.list_price
            self.name = self.product_id.display_name
            
    # @api.constrains('budget_account_ids')
    # def _check_budget_account(self):
    #     for rec in self:
    #         if not rec.budget_account_ids or not rec.budget_account_ids.code:
    #             raise ValidationError(_("Budget account code must exist in the Chart of Accounts."))

    # === Constraints ===
    @api.constrains('product_id')
    def _check_product_exists(self):
        for rec in self:
            if not rec.product_id:
                raise ValidationError(_("Product is required and must exist in the master list."))

    @api.constrains('product_qty')
    def _check_positive_quantity(self):
        for rec in self:
            if rec.product_qty <= 0:
                raise ValidationError(_("Quantity must be greater than zero."))
