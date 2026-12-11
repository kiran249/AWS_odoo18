from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo import models,fields,api
from lxml import etree
import json


class EmployeeTransfer(models.Model):
    _name = "employee.transfer"
    _description = "Employee Transfer"
    _inherit = ["mail.thread", "mail.activity.mixin", "auth.document.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        readonly=True,
        copy=False,
        default="New",
    )

    segment1 = fields.Many2one(
        "account.analytic.account",
        string="From Organization",
        required=True,
    )

    employee_ids = fields.Many2many(
        "hr.employee",
        "employee_transfer_employee_rel",
        "transfer_id",
        "employee_id",
        string="Employees",
        required=True,
        domain="[('segment1', '=', segment1),('state', '=', 'active'),('sub_status_id.status_type', '=', 'active')]")

    transfer_date = fields.Date(
        string="Transfer Date",
        required=True,
        default=fields.Date.context_today,
    )

    state = fields.Selection(
        [
            ("done", "Transferred"),
            ("cancel", "Cancelled"),
        ],
        string="Status",
        default="draft",
        required=True,
        copy=False,
    )
    allowed_organization_ids = fields.Many2many(
    "account.analytic.account",
    compute="_compute_allowed_organization_ids",
    string="Allowed Organizations",
    )

    to_organization_id = fields.Many2one(
    "account.analytic.account",
    string="To Organization",
    required=True,
    domain="[('id', 'in', allowed_organization_ids), ('id', '!=', segment1)]")

    attachment_ids = fields.Many2many(
        "ir.attachment",
        relation="employee_transfer_attachment_rel",
        column1="employee_transfer_id",
        column2="attachment_id",
        string="Supporting Documents",
    )
    remarks = fields.Text(
        string="Description",
    )

    def write(self, vals):
        res = super().write(vals)

        if vals.get("state") == "active":
            for transfer in self:
                for employee in transfer.employee_ids:
                    employee.sudo().write({
                        "segment1": transfer.to_organization_id.id,
                    })
        return res

    @api.depends("segment1")
    @api.depends_context("uid", "company")
    def _compute_allowed_organization_ids(self):
        plan = self.env["account.analytic.plan"].search(
            [("segments", "=", "segment1")],
            limit=1,
        )

        for record in self:
            if (
                not plan
                or plan not in self.env.company.allowed_analytic_plan_ids
            ):
                record.allowed_organization_ids = False
                continue

            allowed_values = self.env.user.allowed_segment1_ids

            if allowed_values:
                domain = [
                    ("id", "child_of", allowed_values.ids),
                    ("block_entries", "=", False),
                ]
            else:
                domain = [
                    ("plan_id", "=", plan.id),
                    ("block_entries", "=", False),
                ]

            record.allowed_organization_ids = self.env[
                "account.analytic.account"
            ].search(domain)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("employee.transfer")
                    or "New"
                )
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
    
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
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
    
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
    
                if allowed_ids:
                    node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
                else:
                    node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
        return res
    


    def _get_organization_domain(self):
        plan = self.env["account.analytic.plan"].search(
            [("segments", "=", "segment1")],
            limit=1,
        )

        if not plan or plan not in self.env.company.allowed_analytic_plan_ids:
            return [("id", "=", False)]

        allowed_values = getattr(
            self.env.user,
            "allowed_segment1_ids",
            self.env["account.analytic.account"],
        )

        if allowed_values:
            return [
                ("id", "child_of", allowed_values.ids),
                ("block_entries", "=", False),
            ]

        return [
            ("plan_id", "=", plan.id),
            ("block_entries", "=", False),
        ]
    
    @api.onchange("segment1")
    def _onchange_segment1(self):
        for record in self:
            record.employee_ids = [(5, 0, 0)]
            record.to_organization_id = False

    @api.constrains(
        "segment1",
        "employee_ids",
        "to_organization_id",
    )
    def _check_transfer_details(self):
        for record in self:
            if (
                record.segment1
                and record.to_organization_id
                and record.segment1 == record.to_organization_id
            ):
                raise ValidationError(
                    _("The destination organization must differ from the source organization.")
                )

            for employee in record.employee_ids:
                if employee.segment1 != record.segment1:
                    raise ValidationError(
                        _("Employee %s does not belong to the selected source organization.")
                        % employee.display_name
                    )

                if (
                    employee.state != "active"
                    or employee.sub_status_id.status_type != "active"
                ):
                    raise ValidationError(
                        _("Only approved employees with Active sub-status can be selected.")
                    )

    def action_cancel_transfer(self):
        self.filtered(
            lambda rec: rec.state == "draft"
        ).write({"state": "cancel"})
