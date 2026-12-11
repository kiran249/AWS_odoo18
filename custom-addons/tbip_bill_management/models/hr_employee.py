from odoo import models, fields,api,_


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    retirement_date = fields.Date(string='Retirement Date')
    is_pensioner = fields.Boolean(string="Pensioner")


    @api.model_create_multi
    def create(self, vals_list):
        employees = super().create(vals_list)

        for employee in employees:
            if employee.is_pensioner and employee.work_contact_id:
                employee.work_contact_id.supplier_rank = 1

        return employees

    def write(self, vals):
        res = super().write(vals)

        if 'is_pensioner' in vals:
            for employee in self:
                if employee.work_contact_id:
                    employee.work_contact_id.supplier_rank = (
                        1 if employee.is_pensioner else 0
                    )

        return res