from odoo import api, fields, models, _
import pytz


class HistoryMove(models.Model):
    _inherit = "history.move"
    _description = "Moves History"

    project_id = fields.Many2one('project.project', string="Project")