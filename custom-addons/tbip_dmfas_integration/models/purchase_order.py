from odoo import fields, models,api, _
from lxml import etree
import json
from odoo.exceptions import ValidationError,UserError
from odoo.tools import float_compare
from collections import defaultdict

class PurchaseOrderIfmis(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'auth.document.mixin']

    partner_domain = fields.Char(compute="_compute_partner_domain_html")


    @api.depends('company_id')
    def _compute_partner_domain_html(self):
        today = fields.Date.today()

        for rec in self:
            domain = (
                "[('supplier_rank','>',0),"
                "('state','=','approved'),"
                "('sub_status_id.status_type','=','active'),"
                "('valid_from','<=','%s'),"
                "('valid_to','>=','%s'),"
                "('is_lending_agencies','=',False),"
                "'|',('parent_id','=',False),('is_company','=',True)"
                "]"
            ) % (today, today)

            rec.partner_domain = domain