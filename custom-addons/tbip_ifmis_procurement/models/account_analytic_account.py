from odoo import models, fields, api
import json


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"
    
    segments = fields.Selection(related='plan_id.segments',store=False,string="Plan Segments")

    ordinator_id = fields.Many2one(
        'res.users',
        string="Ordinator Name",
        compute="_compute_ordinator",
        inverse="_inverse_ordinator",
        store=True,
        recursive=True
    )

    ordinator_employee = fields.Many2one(
        'hr.employee',
        related='ordinator_id.employee_id',
        string="Ordinator Employee",
        store=True
    )
    ordinator_employee_id=fields.Integer(related='ordinator_id.employee_id.id',string="Ordinator ID",store=True)

    ordinator_barcode = fields.Char(
        related='ordinator_id.barcode',
        string="Ordinator Employee ID",
        store=True
    )
    

    hod_id = fields.Many2one(
        'res.users',
        string="HoD"
    )
    hod_barcode = fields.Char(
        related='hod_id.barcode',
        string="HoD Employee ID",
        store=True
    )

    hod_employee = fields.Many2one(
        'hr.employee',
        related='hod_id.employee_id',
        string="Head of Department Employee",
        store=True
    )
    hod_employee_id=fields.Integer(related='hod_id.employee_id.id',string="HoD ID",store=True)
    ordinator_domain = fields.Char(compute="_compute_ordinator_domain",store=False)
    hod_domain = fields.Char(compute="_compute_hod_domain",store=False)
    
    
    def _compute_ordinator_domain(self):
        own_group = self.env.ref(
            'tbip_ifmis_procurement.group_ordinator_own_organization'
        )
        all_group = self.env.ref(
            'tbip_ifmis_procurement.group_ordinator_all_organization'
        )
    
        for rec in self:
            domain = [
                ('employee_id', '!=', False),
                ('groups_id', 'in', [own_group.id, all_group.id]),
                ('state', '=', 'active'),  
                ('sub_status_id.status_type', '=', 'active'),
                '|',
                ('allowed_segment1_ids', '=', False),
                ('allowed_segment1_ids', 'parent_of', rec.id),
            ]    
            rec.ordinator_domain = json.dumps(domain)
            
            
    def _compute_hod_domain(self):
        for rec in self:
            domain = [
                ('employee_id', '!=', False),
                ('state', '=', 'active'),  
                ('sub_status_id.status_type', '=', 'active'),
                '|',
                ('allowed_segment1_ids', '=', False),
                ('allowed_segment1_ids', 'parent_of', rec.id),
            ]
            rec.hod_domain = json.dumps(domain)
            

    @api.depends('parent_id', 'parent_id.ordinator_id')
    def _compute_ordinator(self):
        for rec in self:
            if rec.parent_id:
                print("-------------------------parent_id", rec.parent_id)
                rec.ordinator_id = rec.parent_id.ordinator_id

   
    def _inverse_ordinator(self):
        pass