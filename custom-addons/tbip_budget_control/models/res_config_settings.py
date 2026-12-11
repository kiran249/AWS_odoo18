from odoo import models,fields,api,_
from odoo.exceptions import ValidationError,UserError
from lxml import etree

class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    coa_level = fields.Integer(
        string="CoA Level",
        config_parameter="tbip_budget_control.coa_level",
    )
    coa_child_policy = fields.Selection(
        selection=[
            ("allow_child", "Allow Child Accounts"),
        ],
        string="Child Account Policy",
        config_parameter="tbip_budget_control.coa_child_policy",
    )

    segment2 = fields.Many2one(
    'account.analytic.account',
    string="Segment 2",
    )
    segment2_technical = fields.Many2one(
        'account.analytic.account',
        string="Segment 2 (Technical Budget)",
    )
    segment2_ebf = fields.Many2one(
        'account.analytic.account',
        string="Segment 2 (Extra Budgetary Funds)",
    )

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        for view_type in ['form']:
            view_meta = res['views'].get(view_type)
            if not view_meta or not view_meta.get('arch'):
                continue

            arch_str = view_meta['arch']
            try:
                arch = etree.fromstring(
                    arch_str.encode('utf-8') if isinstance(arch_str, str) else arch_str
                )
            except Exception:
                continue

            for seg_field in ('segment2', 'segment2_technical', 'segment2_ebf'):
                for node in arch.xpath(f"//field[@name='{seg_field}']"):
                    node.set("domain", "[('plan_id.source_of_fund', '=', True)]")

            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res


    def set_values(self):
        super().set_values()
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param(
            'tbip_budget_control.segment2', str(self.segment2.id or '')
        )
        ICP.set_param(
            'tbip_budget_control.segment2_technical', str(self.segment2_technical.id or '')
        )
        ICP.set_param(
            'tbip_budget_control.segment2_ebf', str(self.segment2_ebf.id or '')
        )

    @api.model
    def get_values(self):
        res = super().get_values()
        ICP = self.env['ir.config_parameter'].sudo()

        v = ICP.get_param('tbip_budget_control.segment2')
        res['segment2'] = int(v) if v and v.isdigit() else False

        v = ICP.get_param('tbip_budget_control.segment2_technical')
        res['segment2_technical'] = int(v) if v and v.isdigit() else False

        v = ICP.get_param('tbip_budget_control.segment2_ebf')
        res['segment2_ebf'] = int(v) if v and v.isdigit() else False

        return res