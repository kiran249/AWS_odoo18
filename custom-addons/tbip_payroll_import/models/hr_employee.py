from odoo import api, models,fields,_
from odoo.exceptions import ValidationError

class HrEmployee(models.Model):
    _inherit = "hr.employee"

    employee_no = fields.Char(
        required=True,
    )

   
    @api.depends("name", "employee_no")
    def _compute_display_name(self):
        super()._compute_display_name()

        for employee in self:
            employee.display_name = (
                f"{employee.name} - {employee.employee_no}"
                if employee.employee_no
                else employee.name or ""
            )

    @api.constrains("employee_no")
    def _check_employee_no_unique(self):
        for rec in self:
            if self.search_count([
                ("employee_no", "=", rec.employee_no),
                ("id", "!=", rec.id),
            ]):
                raise ValidationError("Employee Number must be unique.")

