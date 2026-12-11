from odoo import models, fields, api, _
from lxml import etree
import json


class ResCompany(models.Model):
    _inherit = 'res.company'
    
    
    cash_plan_frequency = fields.Selection([
        ('quarterly', 'Quarterly'),
        ('monthly', 'Monthly'),
        ('weekly', 'Weekly')
    ], string='Cash Plan Frequency', default='monthly', tracking=True)
    
    enable_cash_plan_control=fields.Boolean(string="Enable Cash Plan Control",help="To Restrict Cash Payments based on Cash Plan.")
   

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        form_meta = res['views'].get('form')
        if not form_meta:
            return res

        arch_str = form_meta.get('arch')
        if not arch_str:
            return res

        try:
            arch = etree.fromstring(arch_str.encode("utf-8"))
        except Exception:
            return res

        company = self.env.company
        budget = company.enable_budget_control
        cash_plan = company.enable_cash_plan_control

        if budget and cash_plan:
            new_label = "Budget/Cash Plan Exempted Organizations"
        elif budget:
            new_label = "Budget Exempted Organizations"
        elif cash_plan:
            new_label = "Cash Plan Exempted Organizations"
        else:
            new_label = "Exempted Organizations"

        for node in arch.xpath("//field[@name='exempted_org']"):
            node.set("string", new_label)
            modifiers = json.loads(node.get("modifiers") or "{}")
            modifiers["string"] = new_label

            node.set("modifiers", json.dumps(modifiers))
        form_meta["arch"] = etree.tostring(arch, encoding="unicode")
        return res
