from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class ProductCategory(models.Model):
    _inherit = "product.category"

    code = fields.Char(
        string="Category Code",
    )
    type = fields.Selection(
        selection=[
            ('consu', 'Goods'),
            ('service', 'Service'),
            ('works', 'Works'),
        ],
        string="Type"
    )

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        args = args or []
        domain = []
        if name:
            domain = ['|', ('code', operator, name), ('name', operator, name)]
        recs = self.search(domain + args, limit=limit)
        return recs.name_get()
    
    def name_get(self):
        res = []
        for categ in self:
            name = categ.name
            if hasattr(categ, "code") and categ.code:
                name = "[%s] %s" % (categ.code, categ.name)
            res.append((categ.id, name))
        return res
