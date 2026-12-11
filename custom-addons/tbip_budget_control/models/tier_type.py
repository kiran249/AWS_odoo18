from odoo import models, fields,api,_

class TierType(models.Model):
    _name = 'tier.type'
    _description = 'Tier Type'

    seq = fields.Integer(string="Seq")
    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True,translate=True)
    tier = fields.Selection([(str(i), str(i)) for i in range(1, 11)],string="Level")
    parent_id=fields.Many2one('tier.type',string="Parent")
    child_ids = fields.One2many('tier.type', 'parent_id', string="Child Tiers")
    parent_path = fields.Char(index=True)
    layer = fields.Selection([
        ('central', 'Central'),
        ('local','Local'),
        ], 'Layer')
    
    # def _get_next_seq(self):
    #     last_record = self.search([('seq', '>', 0)], order="seq desc", limit=1)
    #     return (last_record.seq or 0) + 1 if last_record else 1


    @api.model
    def _ensure_default_records(self):
        if self.search_count([]) == 0:
            self.create([
                {"seq": 1, "code": "T1", "name": "Central"},
                {"seq": 2, "code": "T2", "name": "Province"},
                {"seq": 3, "code": "T3", "name": "District"},
            ])

    @api.model
    def init(self):
        self._ensure_default_records()
        
    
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