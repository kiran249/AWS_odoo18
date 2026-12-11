from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    project_org_plan_id = fields.Many2one(
        'account.analytic.plan',
        string='Organisation',
        help='Plan used for Department, Implementing Agency, Budget Head.')
    project_programme_plan_id = fields.Many2one(
        'account.analytic.plan',
        string='Programme ',
        help='Plan used for Programme linkage.')
    project_geo_plan_id = fields.Many2one(
        'account.analytic.plan',
        string='Geo-Location',
        help='Plan used for Province, District, Village.')
    project_funding_plan_id = fields.Many2one(
        'account.analytic.plan',
        string='Source of Fund',
        help='Plan used for Funding Agency.')
    project_analytic_plan_id = fields.Many2one(
        'account.analytic.plan',
        string='Project Analytic',
        help='Plan under which analytic accounts are auto-created for each project.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    project_org_plan_id = fields.Many2one(
        related='company_id.project_org_plan_id', readonly=False,
        string='Organisation Plan')
    project_programme_plan_id = fields.Many2one(
        related='company_id.project_programme_plan_id', readonly=False,
        string='Programme Plan')
    project_geo_plan_id = fields.Many2one(
        related='company_id.project_geo_plan_id', readonly=False,
        string='Geo-Location Plan')
    project_funding_plan_id = fields.Many2one(
        related='company_id.project_funding_plan_id', readonly=False,
        string='Source of Fund Plan')
    project_analytic_plan_id = fields.Many2one(
        related='company_id.project_analytic_plan_id', readonly=False,
        string='Project Analytic Plan')
