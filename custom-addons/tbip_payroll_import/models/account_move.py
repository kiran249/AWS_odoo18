from odoo import api, models,fields,_

class AccountMove(models.Model):
    _inherit = "account.move"

    payroll_import_id = fields.Many2one(
        "payroll.import",
        string="Payroll Import",
        copy=False,
    )
    payroll_import_count = fields.Integer(compute="_compute_payroll_import_count")
    payroll_document_type = fields.Selection([
        ("salary", "Salary Bill"),
        ("tax", "Tax Voucher"),
        ("sso","SSO"),
        ("loan", "Loan"),
    ], string="Payroll Document Type", copy=False, index=True)
    def _compute_payroll_import_count(self):
        for move in self:
            move.payroll_import_count = 1 if move.payroll_import_id else 0

    def action_open_payroll_import(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Payroll Import",
            "res_model": "payroll.import",
            "view_mode": "form",
            "res_id": self.payroll_import_id.id,
        }