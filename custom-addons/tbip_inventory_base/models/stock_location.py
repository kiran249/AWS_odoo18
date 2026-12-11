import json

from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import UserError

TREASURY_TYPE_SELECTION = [
    ('central_treasury', 'State Treasury'),
    ('provincial_treasury', 'Provincial Treasury'),
    ('district_treasury', 'District Treasury'),
    ('self_processing', 'Self Processing'),
]

class StockLocation(models.Model):
    _inherit = "stock.location"

    # Segments carried by the location. Default from the location's
    # warehouse (native warehouse_id), but individually overridable.
    segment1 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment2 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment3 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment4 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment5 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment6 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment7 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment8 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment9 = fields.Many2one('account.analytic.account',
                               compute="_compute_location_segments", store=True)
    segment10 = fields.Many2one('account.analytic.account',
                                compute="_compute_location_segments", store=True)

    treasury_type = fields.Selection(
        selection=TREASURY_TYPE_SELECTION,
        string="Treasury Type",
    )
    responsible_user_id = fields.Many2one(
        "res.users", string="Responsible User",
        help="User notified when cheque stock at this treasury location "
             "falls below the configured warning limit.",
    )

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
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for node in arch.xpath("//field"):
            field_name = node.get('name')
            if not field_name or not field_name.startswith('segment'):
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1,
            )
            if not plan or plan not in company_allowed_plans:
                node.set('invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
            node.set('string', plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(
                user, allowed_field, self.env['account.analytic.account'],
            )
            allowed_ids = allowed_values.ids
            if allowed_ids:
                node.set(
                    'domain',
                    f"[('id','child_of',{allowed_ids}),"
                    f"('block_entries','=',False)]",
                )
            else:
                node.set(
                    'domain',
                    f"[('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]",
                )
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    @api.depends(
        "location_id", "warehouse_id",
        "warehouse_id.segment1", "warehouse_id.segment2",
        "warehouse_id.segment3", "warehouse_id.segment4",
        "warehouse_id.segment5", "warehouse_id.segment6",
        "warehouse_id.segment7", "warehouse_id.segment8",
        "warehouse_id.segment9", "warehouse_id.segment10",
    )
    def _compute_location_segments(self):
        for loc in self:
            wh = loc.warehouse_id
            for i in range(1, 11):
                fname = "segment%d" % i
                loc[fname] = wh[fname] if wh else False
