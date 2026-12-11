import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError



class AccountAnalyticPlan(models.Model):
    _inherit = 'account.analytic.plan'

    source_of_fund = fields.Boolean(
        string='Source of Fund'
    )