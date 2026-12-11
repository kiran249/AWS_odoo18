from odoo import fields, models, api, _
from odoo.exceptions import ValidationError, UserError

class PurchaseRequisition(models.Model):
    _inherit = "purchase.requisition"

    department_id = fields.Many2one(
        "hr.department",
        string="Department",
        default=lambda self: self.env.user.employee_id.department_id.id if self.env.user.employee_id else False,
        required=False,
        tracking=True,
    )
    agreement_type = fields.Selection(
        [
            ("standard", "Standard"),
            ("max_delivery", "Max Delivery"),
            ("min_delivery", "Min Delivery"),
        ],
        string="Agreement Types",
        default="standard",
        required=True,
        tracking=True,
    )

    approval_check_required = fields.Boolean(
        string="Financial Approval Required",
        compute="_compute_approval_check_required",
        store=False
    )

    # state = fields.Selection(
    #     selection=[
    #         ('draft', 'Draft'),
    #         ('pending_approval', 'Pending Approval'),
    #         ('confirmed', 'Approved'),
    #         ('done', 'Closed'),
    #         ('cancel', 'Cancelled')
    #     ],
    #     string='Status', tracking=True, required=True,
    #     copy=False, default='draft')
    
    state = fields.Selection(
    selection_add=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('confirmed', 'Approved'),
            ('done', 'Closed'),
            ('cancel', 'Cancelled')
        ],default='draft',ondelete={
        'draft': 'set default',
        'pending_approval': 'set default',
        'confirmed': 'set default',
        'done': 'set default',
        'cancel': 'set default',
    })

    active_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("active", "Active"),
            ("expired", "Expired"),
            ("suspended", "Suspended"),
            ("terminated", "Terminated"),
            ("edit", "Edit/Update"),
            ("closed", "Closed"),
        ],
        string="Operational Status",
        default="draft",
        tracking=True,
        readonly=True
    )
    agreement_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("pending", "Pending"),
            ("returned", "Returned"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("cancelled", "Cancelled")
        ],
        string="Agreement Status",
        default="draft",
        tracking=True,
        required=True,
    )
    version = fields.Integer(
        string="Agreement Version",
        default=1,
        tracking=True,
        readonly=True
    )

    # user_has_approved = fields.Boolean(
    #     string="Current User Already Approved",
    #     compute="_compute_user_has_approved",
    #     store=False
    # )
    edit = fields.Boolean(
        string="Edit",
        default=False,)
    
    agreement = fields.Selection([
            ("framework", "Framework"),
            ("multiyear", "Multi Year")],string="Agreements")
    
    agreement_reference = fields.Char(
        string="E-Procurement Ref.",
        copy=False,
    )

    _sql_constraints = [
        ('agreement_reference_unique',
         'unique(agreement_reference)',
         'Agreement Reference Number must be unique!'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
    
        for record in records:
            if not record.name or record.name in ("New", _("New")) or record.name.startswith("BO"):
                if record.agreement == "framework":
                    record.name = self.env["ir.sequence"].next_by_code(
                        "framework.agreement"
                    ) or "/"
                elif record.agreement == "multiyear":
                    record.name = self.env["ir.sequence"].next_by_code(
                        "multiyear.contract"
                    ) or "/"
    
        return records


    def write(self, vals):
        if vals:
            for rec in self:
                vals['version'] = rec.version + 1
        return super().write(vals)

    # @api.depends("approval_l1_user_id", "approval_l2_user_id")
    # def _compute_user_has_approved(self):
    #     for rec in self:
    #         rec.user_has_approved = rec.approval_l1_user_id.id == self.env.uid or rec.approval_l2_user_id.id == self.env.uid


    @api.depends_context("uid")
    def _compute_approval_check_required(self):
        param_value = self.env["ir.config_parameter"].sudo().get_param("purchase.approval_check_required", "False")
        required = param_value.lower() in ["true", "1"]
        for rec in self:
            rec.approval_check_required = required

    # def _add_history(self, action, remark=None):
    #     for rec in self:
    #         self.env['purchase.requisition.history'].create({
    #             'agreement_id': rec.id,
    #             'user_id': self.env.user.id,
    #             'date': fields.Datetime.now(),
    #             'old_state': rec._fields['state'].convert_to_export(rec.state, rec),
    #             'new_state': action,
    #             'remark': remark or '',
    #         })

    def action_submit(self):
        for requisition in self:
            if not requisition.line_ids:
                raise UserError(_("You cannot submit an Agreement without at least one line."))
        self._add_history("Submit")
        self.approval_l1_user_id = False
        self.approval_l2_user_id = False
        self.write({'agreement_state': 'submitted','active_state': 'draft'})
        return True
    
    def action_edit_update(self):
        self._add_history("Edit/Update")
        self.write({'active_state': 'edit'})
        return True

    def action_cancel_request(self):
        self._add_history("Cancel Request")
        self.write({'active_state': 'active'})
        return True

    def action_approve_step1(self):
        self._add_history("First Approval")
        self.approval_l1_user_id = self.env.user
        self.write({'agreement_state': 'pending' })
        return True

    def action_final_approve(self):
        self._add_history("Final Approval")
        self.approval_l2_user_id = self.env.user
        self.write({'agreement_state': 'approved', 'active_state': 'active'})
        
        return True

    def action_reject(self):
        return {
            'name': 'Reject Requisition',
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.requisition.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_id': self.id},
        }
    
    def action_return(self):
        return {
            'name': 'Return Requisition',
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.requisition.return.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_id': self.id},
        }

    # def action_edit_update(self):
    #     self._add_history("Edit/Update")
    #     self.write({'edit': True})
    #     return True
    
    def cancel_action(self):
        self._add_history("Cancelled")
        self.write({'agreement_state': 'cancelled'})

    def unlink(self):
        for requisition in self:
            if requisition.agreement_state != "draft":
                raise UserError(
                    _("You can only delete Agreement in Draft state.")
                )
        return super(PurchaseRequisition, self).unlink()
    
    def action_draft(self):
        self._add_history("Reset To Draft")
        self.write({'agreement_state': 'draft','active_state': 'draft'})
        
        return True
    
    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)

        if view_type == "form":
            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name:
                    continue

                parent = node.getparent()
                if parent is not None and parent.tag in ("list", "form"):
                    continue

                if field_name in ("version", "active_state","approval_check_required","name"):
                    node.set("readonly", "1")
                else:
                    node.set("readonly", "agreement_state not in ('draft','rejected')")

        return arch, view
    
    @api.onchange('date_start', 'date_end')
    def _onchange_dates_assign_to_lines(self):
        if self.date_start or self.date_end:
            for line in self.line_ids:
                if not line.price_valid_from:
                    line.price_valid_from = self.date_start
                if not line.price_valid_to:
                    line.price_valid_to = self.date_end
                    
class PurchaseAgreementLine(models.Model):
    _inherit = "purchase.requisition.line"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context

        parent_id = ctx.get("default_requisition_id")
        print("===================================", parent_id)
        if parent_id:
            parent = self.env["purchase.requisition"].browse(parent_id)
            if parent.agreement == "multiyear":
                res["product_qty"] = 1

        return res

    framework_category = fields.Selection(
        selection=[
            ('consu', 'Goods'),
        ],
        string="Product Type"
    )
    multiyear_category = fields.Selection(
        selection=[
            ('service', 'Service'),
            ('works', 'Works'),
        ],
        string="Product Types"
    )

    categ_id = fields.Many2one(
            "product.category",
            string="Product Category",
        )

    min_qty = fields.Float(
        string="Minimum Quantity",
        help="Minimum delivery quantity for Minimum Delivery Agreements"
    )

    max_qty = fields.Float(
        string="Maximum Quantity",
        help="Maximum delivery quantity for Maximum Delivery Agreements."
    )

    price_valid_from = fields.Date(
        string="Price Valid From"
    )

    price_valid_to = fields.Date(
        string="Price Valid To",
    )

    quality_spec = fields.Html(
        string="Quality Specifications"
    )
    product_domain = fields.Char(string="Product Domain", compute="_compute_product_domain")
    show_supplier_info = fields.Boolean(
        string="Show Supplier Info",
        compute='_compute_show_supplier_info'
    )
    vendor_id = fields.Many2one(
    'res.partner',
    related='requisition_id.vendor_id',
    store=False,
    readonly=True
    )
    terms_delivery = fields.Html(
        string="Delivery terms",
        help="Delivery terms",
        translate=True,
        sanitize=True,
    )
    sla = fields.Html(
        string="Service Level Agreements (SLAs)",
        translate=True,
        sanitize=True,
    )
    performance_standards = fields.Html(
        string="Performance standards",
        help="Quality KPIs, acceptance criteria and measurement metrics.",
        translate=True,
        sanitize=True,
    )
    agreement_type = fields.Selection(
        related="requisition_id.agreement_type",
        string="Agreement Type",
        readonly=True,
        store=True
    )

    @api.onchange("line_ids")
    def _onchange_date_check(self):
        parent = self.requisition_id
        if not parent:
            return

        if not parent.date_start or not parent.date_end:
            raise UserError(_("You cannot add lines because the parent agreement has no start/end date."))


    @api.onchange("price_valid_from", "price_valid_to")
    def _onchange_date_validity(self):
        parent = self.requisition_id
        if not parent:
            return
        if self.price_valid_from and self.price_valid_from < parent.date_start:
            self.price_valid_from = False
            return {
                'warning': {
                    'title': _("Invalid Date"),
                    'message': _("The 'Price Valid From' date cannot be earlier than the Agreement Start Date."),
                }
            }
        if self.price_valid_to and self.price_valid_to > parent.date_end:
            self.price_valid_to = False
            return {
                'warning': {
                    'title': _("Invalid Date"),
                    'message': _("The 'Price Valid To' date cannot be later than the Agreement End Date."),
                }
            }
        if self.price_valid_from and self.price_valid_to and self.price_valid_to < self.price_valid_from:
            self.price_valid_to = False
            return {
                'warning': {
                    'title': _("Invalid Date Range"),
                    'message': _("The 'Valid To' date cannot be earlier than the 'Valid From' date."),
                }
            }


    @api.depends('requisition_id.agreement_type')
    def _compute_show_supplier_info(self):
        for line in self:
            line.show_supplier_info = line.requisition_id.agreement_type != 'standard'


    @api.depends('framework_category','multiyear_category', 'categ_id')
    def _compute_product_domain(self):
        for line in self:
            domain = []
            if line.framework_category:
                domain.append(('type', '=', line.framework_category))
            elif line.multiyear_category:
                domain.append(('type', '=', line.multiyear_category))
            if line.categ_id:
                domain.append(('categ_id', 'child_of', line.categ_id.id))
            line.product_domain = str(domain) if domain else "[]"
    
    @api.onchange("price_valid_from", "price_valid_to")
    def _check_validity_within_requisition(self):
        for line in self:
            if line.requisition_id:
                req_start = line.requisition_id.date_start
                req_end = line.requisition_id.date_end

                if line.price_valid_from and req_start and line.price_valid_from < req_start:
                    raise ValidationError(
                        _("Price Valid From (%s) cannot be earlier than Agreement Start Date (%s).")
                        % (line.price_valid_from, req_start)
                    )

                if line.price_valid_to and req_end and line.price_valid_to > req_end:
                    raise ValidationError(
                        _("Price Valid To (%s) cannot be later than Agreement End Date (%s).")
                        % (line.price_valid_to, req_end)
                    )

                if (
                    line.price_valid_from
                    and line.price_valid_to
                    and line.price_valid_from > line.price_valid_to
                ):
                    raise ValidationError(
                        _("Price Valid From cannot be later than Price Valid To.")
                    )

    
    def action_open_approve_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Approve Line',
            'res_model': 'purchase.requisition.line',
            'view_mode': 'form',
            'res_id': self.id,
            'view_id': self.env.ref('tbip_ifmis_procurement.purchase_requisition_line_form_view_ifmis').id,
        }