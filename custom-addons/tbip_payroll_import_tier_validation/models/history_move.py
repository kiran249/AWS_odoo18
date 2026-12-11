from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _inherit = "history.move"

    payroll_import_id = fields.Many2one( "payroll.import",string="Payroll Import",ondelete="cascade",)

    