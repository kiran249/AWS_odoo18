from odoo import api, fields, models, _
from odoo.exceptions import UserError



class AccountChapter(models.Model):
    _name = "account.chapter"
    _description="Account Chapter"
    _rec_name="name"
    _parent_name = "parent_id"
    _parent_store = True  
    
    
    name=fields.Char(string="Name",translate=True)
    sequence = fields.Integer(string="Sequence",default=lambda self: self._get_next_seq())
    parent_id=fields.Many2one('account.chapter',string="Parent")
    child_ids = fields.One2many('account.chapter', 'parent_id', string="Child Chapters")
    parent_path = fields.Char(index=True)
    account_ids=fields.Many2many('account.account',string="Accounts",context={'show_parent_account': True})
    code=fields.Char(string="Code")
    
    def _get_next_seq(self):
        last_record = self.search([('sequence', '>', 0)], order="sequence desc", limit=1)
        return (last_record.sequence or 0) + 1 if last_record else 1
    
    
    def name_get(self):
        return [(record.id, record.display_name or record.name) for record in self]

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        args = args or []
        domain = []
        if name:
            domain = ['|', ('name', operator, name), ('code', operator, name)]
        recs = self.search(domain + args, limit=limit)
        return recs.name_get()
    
    
    @api.depends('name', 'code')
    def _compute_display_name(self):
        for record in self:
            if record.code:
                record.display_name = f"{record.name} - [{record.code}]"
            else:
                record.display_name = record.name
    
    # @api.depends('name', 'code', 'parent_id.display_name')
    # def _compute_display_name(self):
    #     for record in self:
    #         # build hierarchical path
    #         parts = []
    #         current = record
    #         while current:
    #             label = f"{record.name} - {record.code}" if current.code else current.name
    #             parts.insert(0, label)
    #             current = current.parent_id
    #         record.display_name = " / ".join(parts)
    
    