import base64
import io
import xlsxwriter
from odoo import _, fields, models
from odoo.exceptions import UserError


class PayrollExportAccountWizard(models.TransientModel):
    _name = 'payroll.export.account.wizard'
    _description = 'Payroll Export Account Wizard'

    import_id = fields.Many2one('payroll.import', required=True, readonly=True)
    code_prefixes = fields.Char(string="Code Prefixes", default="6",
                                help="Comma separated, e.g. 60,61,62")
    account_ids = fields.Many2many('account.account', string="Accounts",
                                   domain="[('code', '=like', '6%')]")

    def action_load_by_prefix(self):
        self.ensure_one()
        prefixes = [p.strip() for p in (self.code_prefixes or '').split(',') if p.strip()]
        if prefixes:
            domain = ['|'] * (len(prefixes) - 1) + [('code', '=like', f"{p}%") for p in prefixes]
            self.account_ids = self.env['account.account'].search(domain)
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'target': 'new',
        }

    def action_export(self):
        self.ensure_one()
        if not self.account_ids:
            raise UserError(_("Select at least one account."))
        self.import_id.account_ids = self.account_ids
        return self.import_id.action_download_payroll_line_template() 