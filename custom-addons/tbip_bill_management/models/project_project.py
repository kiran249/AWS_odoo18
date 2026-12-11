from odoo import models,api,fields,_



class ProjectProject(models.Model):
    _inherit = 'project.project'
    
    off_budget=fields.Boolean(related="x_plan6_id.off_budget")
    donor_reference = fields.Char(string="Donor Reference")