from odoo import models,fields,api
from odoo.exceptions import UserError,ValidationError
from lxml import etree
from odoo.http import request
import io
import json
import base64
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

try:
    from openpyxl import Workbook
except ImportError:
    Workbook = None

from openpyxl.styles import (
    Font,
    PatternFill,
    Alignment,
)



class HrEmployee(models.Model):
    _inherit = "hr.employee"

    segment1=fields.Many2one('account.analytic.account')
    employee_no=fields.Char(string="Employee ID", copy=False)
    grade_step = fields.Integer(string='Step Within Grade')
    joining_date = fields.Date(string='Date of Joining')
    bank_id=fields.Many2one('res.bank',string="Bank")
    branch=fields.Char(string="Branch")
    account_no=fields.Char(string="Account No.")
    employee_type = fields.Selection(
    selection_add=[
        ('permanent', 'Permanent'),
        ('part_time', 'Part Time'),
    ],
    ondelete={
        'permanent': 'set default',
        'part_time': 'set default',
    },
    )
    sub_status_id = fields.Many2one('sub.status', string="Sub Status", default=lambda self: self._default_sub_status(),
                                        domain=[
        ("model_ids.model", "=", "hr.employee"),
    ],)
    sub_status_type = fields.Selection(
    related="sub_status_id.status_type",
    string="Sub Status Type",
    )
    


    @api.model
    def _default_sub_status(self):
        return self.env['sub.status'].search([('status_type', '=', 'new')], limit=1)

    _sql_constraints = [
        (
            "employee_no_company_uniq",
            "unique(employee_no, company_id)",
            "Employee ID must be unique per company.",
        ),
    ]


    def _get_employee_sub_status(self, status_name):
        """Find an employee sub-status by its technical status type."""
        return self.env["sub.status"].search([
            ("model_ids.model", "=", "hr.employee"),
            ("status_type", "=", status_name.lower()),
        ], limit=1) 
    
    def write(self, vals):
        res = super().write(vals)

        if self.env.context.get("skip_employee_sub_status_update"):
            return res

        for employee in self:
            if employee.state == "active":
                if employee.sub_status_id.status_type in ("retired", "suspended"):
                    continue
                active_status = employee._get_employee_sub_status("active")
                
                if active_status:
                    employee.with_context(
                        skip_employee_sub_status_update=True
                    ).write({
                        "sub_status_id": active_status.id,
                    })
                else:
                    raise ValidationError("Please Configure Substatus")    

        return res

    @api.constrains("sub_status_id", "retirement_date")
    def _check_retirement_date(self):
        for rec in self:
            if (
                rec.sub_status_id
                and rec.sub_status_id.name.strip().lower() == "retired"
                and not rec.retirement_date
            ):
                raise ValidationError("Retirement Date is required when Sub Status is Retired.")

                      
     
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
    

    @api.model
    def action_download_employee_template(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Employee Master Template'

        headers = [
            'Employee Name',
            'Employee ID',
            'National ID',
            'Employee Type',
            'Department',
            'Designation',
            'Date of Joining',
            'Bank Name',
            'Branch',
            'Account Number',
        ]
        column_widths = [20, 20, 20, 20, 30, 20, 25, 25, 25, 25]

        header_font = Font(bold=True, size=11)
        header_fill = PatternFill(fill_type='solid', fgColor='D9EAD3')
        header_alignment = Alignment(horizontal='center', vertical='center')

        for col_num, (header, width) in enumerate(zip(headers, column_widths), start=1):
            cell = sheet.cell(row=1, column=col_num, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            sheet.column_dimensions[get_column_letter(col_num)].width = width

        sheet.row_dimensions[1].height = 25

        # dropdown for Employee Type (column D, rows 2-1000)
        type_validation = DataValidation(
            type='list',
            formula1='"Permanent,Part Time"',
            allow_blank=True,
            showErrorMessage=True,
            errorTitle='Invalid Employee Type',
            error='Choose Permanent or Part Time.',
        )
        sheet.add_data_validation(type_validation)
        type_validation.add('D2:D1000')

        # keep IDs and account numbers as text so leading zeros survive
        for column_letter in ('B', 'C', 'J'):
            for row in range(2, 1001):
                sheet[f'{column_letter}{row}'].number_format = '@'

        output = io.BytesIO()
        workbook.save(output)

        attachment = self.env['ir.attachment'].create({
            'name': 'Employee_Master_Template.xlsx',
            'type': 'binary',
            'datas': base64.b64encode(output.getvalue()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }