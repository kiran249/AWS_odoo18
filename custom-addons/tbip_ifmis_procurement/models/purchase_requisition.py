from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from datetime import date
from lxml import etree
import json

class PORequisition(models.Model):
    _name = "po.requisition"
    _description = "PO Requisition"
    _inherit = ["mail.thread", "mail.activity.mixin"] 
    _order = "id desc"

    name = fields.Char(
        string="Requisition Number", readonly=True, copy=False,
        default="/",
        help="Auto-generated from sequence.",
        translate=True
    )
    # state = fields.Selection([
    #     ('draft', 'Draft'),
    #     ('pending', 'Submitted'),
    #     ('in_approval', 'In Approval'),
    #     ('approved', 'Approved'),
    #     ('rejected', 'Rejected'),
    #     ('cancelled', 'Cancelled'),
    # ], string="Status", default="draft", tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('approved', 'Approved'),
        ('cancel', 'Cancelled'),
        ], 'Status', default='draft', index=True, required=True, readonly=True, copy=False, tracking=True)

    priority = fields.Selection(
        [('3', 'Emergency'), ('2', 'High'), ('1', 'Normal'), ('0', 'Low')],
        string="Priority", default="1", tracking=True
    )
    justification = fields.Text(string="Justification")

    currency_id = fields.Many2one(
        "res.currency", string="Currency",
        default=lambda self: self.env.company.currency_id.id, required=True
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        required=True,
        default=lambda self: self.env.company
    )
    amount_total = fields.Monetary(
        string="Total Value", currency_field="currency_id",
        compute="_compute_amount_total", store=True, tracking=True
    )
    requisition_ids = fields.One2many('po.requisition.line', 'requisition_id', string="Requisition Line")
    department_id = fields.Many2one("hr.department", string="Department",tracking=True)
    reject_reason = fields.Char(string="Reject Reason")
    rejected_by_approver_id = fields.Many2one('res.users', string="Rejected By")
    organisation_id = fields.Many2one(
        'account.analytic.account',
        string="Organisation"
    )
    program_id = fields.Many2one('account.analytic.account',string="Program")
    location_id = fields.Many2one('account.analytic.account',string="Location")
    source_of_fund_id = fields.Many2one('account.analytic.account',string="Source Of Fund")
    project_id = fields.Many2one('account.analytic.account',string="Project")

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


    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user."""
        res = super().default_get(fields_list)
        user = self.env.user
        if self.env.user.employee_id and self.env.user.employee_id.department_id:
            res['department_id'] = self.env.user.employee_id.department_id.id
        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res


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
        
        
        for o2m_tree in arch.xpath("//field[@name='requisition_ids']/list"):
            for node in o2m_tree.xpath(".//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)],
                    limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue

                node.set("string", plan.name or field_name.capitalize())

        
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        
        
        
        tree_meta = res['views'].get('list')
        if tree_meta and tree_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(tree_meta['arch'].encode('utf-8'))
            except Exception:
                return res

            company = self.env.company

            for btn in tree_arch.xpath("//header/button"):
                btn_name = btn.get("name")

                

            tree_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')

        return res

    # encumbrance_enabled_flag = fields.Boolean(
    #     compute="_compute_control_flags",
    #     store=False
    # )
    # budget_disabled_flag = fields.Boolean(
    #     compute="_compute_control_flags",
    #     store=False
    # )
    budget_control_mode = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("advisory", "Advisory"),
            ("absolute", "Absolute"),
        ],
        string="Budget Control Mode")

    budget_validation_level = fields.Selection(
        [
            ("none", "None"),
            ("commitment", "Commitment"),
            ("obligation", "Obligation"),
            ("expense", "Expense"),
        ],
        string="Budget Validation Level")
    project_reference_number = fields.Char(string="Project Reference Number")
    project_description = fields.Char(string="Project Description")
    contract_reference_number = fields.Char(string="Contract Reference Number")
    implementing_agency = fields.Char(string="Implementing Agency")
    funding_agency = fields.Char(string="Funding Agency")
    effective_date = fields.Date(string="Effective Date")
    # history_ids = fields.One2many(
    #     "purchase.requisition.history", "po_requisition_id", string="History"
    # )
    base_amount_total = fields.Monetary(string="Total Values", compute="_compute_amount_total", store=True, currency_field="company_currency_id")
    company_currency_id = fields.Many2one(
        "res.currency",
        string="Company Currency",
        default=lambda self: self.env.company.currency_id.id,
        readonly=True
    )
    show_base_amount = fields.Boolean(compute="_compute_show_base_amount",string="Show Base Amount",store=False)
    currency_label = fields.Char(
        compute="_compute_currency_label", store=True
    )
    base_currency_label = fields.Char(
        compute="_compute_base_currency_label", store=True
    )
    approval_l1_user_id = fields.Many2one("res.users", string="L1 Approved By", readonly=True)
    approval_l2_user_id = fields.Many2one("res.users", string="L2 Approved By", readonly=True)

    user_has_approved = fields.Boolean(
        string="Current User Already Approved",
        compute="_compute_user_has_approved",
        store=False
    )

    @api.depends("approval_l1_user_id", "approval_l2_user_id")
    def _compute_user_has_approved(self):
        for rec in self:
            rec.user_has_approved = rec.approval_l1_user_id.id == self.env.uid or rec.approval_l2_user_id.id == self.env.uid

    def unlink(self):
        for requisition in self:
            if requisition.state != "draft":
                raise UserError(
                    _("You can only delete Purchase Requisitions in Draft state.")
                )
        return super(PORequisition, self).unlink()

    @api.constrains('requisition_ids', 'state')
    def _check_requisition_lines_on_submit(self):
        for record in self:
            if record.state == 'draft' and not record.requisition_ids:
                raise ValidationError(_("At least one line item is required to submit the requisition."))

    @api.constrains('effective_date')
    def _check_effective_date_not_past(self):
        for record in self:
            if record.effective_date and record.effective_date < date.today():
                raise ValidationError(_("Effective Date cannot be in the past."))
            
    @api.depends("currency_id")
    def _compute_currency_label(self):
        for rec in self:
            if rec.currency_id:
                rec.currency_label = f"Total Value in {rec.currency_id.name or rec.currency_id.symbol} :"
            else:
                rec.currency_label = "Total Value"

    @api.depends("company_currency_id","currency_id")
    def _compute_base_currency_label(self):
        for rec in self:
            if rec.show_base_amount:
                rec.base_currency_label = f"Total Value in {rec.company_currency_id.name or rec.currency_id.symbol} :"
            else:
                rec.base_currency_label = "Total Value"

    @api.depends('currency_id')
    def _compute_show_base_amount(self):
        for rec in self:
            rec.show_base_amount = rec.currency_id and rec.currency_id != rec.company_currency_id

    # @api.model
    # def default_get(self, fields):
    #     res = super().default_get(fields)
    #     IrConfig = self.env['ir.config_parameter'].sudo()
    #     res['encumbrance_enabled_flag'] = IrConfig.get_param("procurement.encumbrance_accounting_enabled") == "True"
    #     budget_mode = IrConfig.get_param("procurement.budget_control_mode", "disabled")
    #     budget_level = IrConfig.get_param("procurement.budget_validation_level", "none")
    #     res['budget_disabled_flag'] = (budget_mode == "disabled" or budget_level == "none")
    #     res['budget_control_mode'] = budget_mode
    #     res['budget_validation_level'] = budget_level
    #     if self.env.user.employee_id and self.env.user.employee_id.department_id:
    #         res['department_id'] = self.env.user.employee_id.department_id.id
    #     return res
    
    
    # @api.depends()
    # def _compute_control_flags(self):
    #     """Compute booleans based on system config parameters"""
    #     IrConfig = self.env['ir.config_parameter'].sudo()

    #     encumbrance_enabled = IrConfig.get_param("procurement.encumbrance_accounting_enabled") == "True"
    #     budget_mode = IrConfig.get_param("procurement.budget_control_mode", "disabled")
    #     budget_level = IrConfig.get_param("procurement.budget_validation_level", "none")

    #     for rec in self:
    #         rec.encumbrance_enabled_flag = encumbrance_enabled

    #         rec.budget_disabled_flag = (budget_mode == "disabled" or budget_level == "none")
    
    # @api.model_create_multi
    # def create(self, vals):
    #     seq = self.env['ir.sequence'].next_by_code('ifmis.purchase.requisition')
    #     if vals.get("name", "/") in ("/", False) and seq:
    #         vals['name'] = seq
    #     res = super(PORequisition, self).create(vals)
    #     return res
    
    @api.model_create_multi
    def create(self, vals_list):
        seq_obj = self.env['ir.sequence']
        
        for vals in vals_list:
            if vals.get("name", "/") in ("/", False):
                seq = seq_obj.next_by_code('ifmis.purchase.requisition')
                if seq:
                    vals['name'] = seq
    
        records = super(PORequisition, self).create(vals_list)
        return records
	    
    @api.depends('requisition_ids.product_qty', 'requisition_ids.price_unit', 'currency_id')
    def _compute_amount_total(self):
        for rec in self:
            total = 0.0
            for line in rec.requisition_ids:
                qty = line.product_qty or 0.0
                price = line.price_unit or 0.0
                subtotal = qty * price
                total += subtotal
            rec.amount_total = total

            if rec.currency_id and rec.show_base_amount:
                rec.base_amount_total = rec.currency_id._convert(
                    total,
                    rec.company_currency_id,
                    rec.company_id,
                    fields.Date.today()
                )
            else:
                rec.base_amount_total = total

    # ==== Constraints ====
    # @api.constrains('department_id')
    # def _check_department_authority(self):
    #     for rec in self:
    #         if self.env.user.has_group("base.group_system"):
    #             continue
    #         emp_dept = self.env.user.employee_id.department_id
    #         if rec.department_id and emp_dept and rec.department_id == emp_dept:
    #             continue
    #         raise ValidationError(_("You do not have authority to create requisitions for this department."))


    def _add_history(self, action, remark=None):
        for rec in self:
            self.env['purchase.requisition.history'].create({
                'po_requisition_id': rec.id,
                'user_id': self.env.user.id,
                'date': fields.Datetime.now(),
                'old_state': rec._fields['state'].convert_to_export(rec.state, rec),
                'new_state': action,
                'remark': remark or '',
            })

    # ==== Workflow Actions ====
    def action_submit(self):
        self._add_history("Submit")
        self.write({'state': 'submitted'})
        return True

    def action_approve_step1(self):
        self._add_history("First Approval")
        self.approval_l1_user_id = self.env.user
        self.write({'state': 'in_approval'})
        return True

    def action_final_approve(self):
        self._add_history("Final Approval")
        self.approval_l2_user_id = self.env.user
        self.write({'state': 'approved'})
        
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

    def action_cancel(self):
        self._add_history("Cancelled")
        self.write({'state': 'cancelled'})
        
        return True
    def action_draft(self):
        self._add_history("Reset To Draft")
        self.write({'state': 'draft'})
        
        return True