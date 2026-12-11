from odoo import fields, models


class FiscalYearCloseWizard(models.TransientModel):
    _inherit = 'fiscal.year.close.wizard'

    check_result_ids = fields.One2many(related='fiscalyear_id.check_result_ids')
    checklist_block_count = fields.Integer(related='fiscalyear_id.checklist_block_count')
    checklist_warning_count = fields.Integer(related='fiscalyear_id.checklist_warning_count')