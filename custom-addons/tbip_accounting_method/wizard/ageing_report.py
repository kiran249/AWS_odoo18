
from odoo import fields, models,api,_
from lxml import etree
import json
from datetime import timedelta

class AgeingReportWiazrd(models.TransientModel):
    _inherit = 'ageing.report.wizard'



    account_ids = fields.Many2many(
        "account.account",
        string="Account",
        domain=[
        ('account_type', 'in', ['asset_receivable', 'liability_payable']),
        ('system_defined', '=', False),
    ]
    )
    