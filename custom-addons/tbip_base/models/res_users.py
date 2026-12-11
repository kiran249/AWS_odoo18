from odoo import models, fields, api,_
from lxml import etree
import json
from odoo.exceptions import AccessDenied
from odoo.exceptions import UserError

class ResUsers(models.Model):
    _inherit = "res.users"

    segment1_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 1",
        help="Default Segment 1 to use in Purchase Requisition."
    )
    allowed_segment1_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment1_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 1",
        help="Analytic accounts allowed for Segment 1."
    )

    segment2_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 2",
        help="Default Segment 2 to use in Purchase Requisition."
    )
    allowed_segment2_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment2_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 2",
        help="Analytic accounts allowed for Segment 2."
    )

    segment3_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 3",
        help="Default Segment 3 to use in Purchase Requisition."
    )
    allowed_segment3_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment3_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 3",
        help="Analytic accounts allowed for Segment 3."
    )

    segment4_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 4",
        help="Default Segment 4 to use in Purchase Requisition."
    )
    allowed_segment4_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment4_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 4",
        help="Analytic accounts allowed for Segment 4."
    )

    segment5_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 5",
        help="Default Segment 5 to use in Purchase Requisition."
    )
    allowed_segment5_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment5_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 5",
        help="Analytic accounts allowed for Segment 5."
    )

    segment6_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 6",
        help="Default Segment 6 to use in Purchase Requisition."
    )
    allowed_segment6_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment6_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 6",
        help="Analytic accounts allowed for Segment 6."
    )

    segment7_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 7",
        help="Default Segment 7 to use in Purchase Requisition."
    )
    allowed_segment7_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment7_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 7",
        help="Analytic accounts allowed for Segment 7."
    )

    segment8_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 8",
        help="Default Segment 8 to use in Purchase Requisition."
    )
    allowed_segment8_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment8_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 8",
        help="Analytic accounts allowed for Segment 8."
    )

    segment9_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 9",
        help="Default Segment 9 to use in Purchase Requisition."
    )
    allowed_segment9_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment9_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 9",
        help="Analytic accounts allowed for Segment 9."
    )

    segment10_id = fields.Many2one(
        'account.analytic.account',
        string="Segment 10",
        help="Default Segment 10 to use in Purchase Requisition."
    )
    allowed_segment10_ids = fields.Many2many(
        'account.analytic.account',
        'res_users_allowed_segment10_rel',
        'user_id', 'segment_id',
        string="Allowed Segment 10",
        help="Analytic accounts allowed for Segment 10."
    )


    segment1_domain = fields.Char(string="Segment 1 Domain", compute="_compute_segment_domains", store=False)
    segment2_domain = fields.Char(string="Segment 2 Domain", compute="_compute_segment_domains", store=False)
    segment3_domain = fields.Char(string="Segment 3 Domain", compute="_compute_segment_domains", store=False)
    segment4_domain = fields.Char(string="Segment 4 Domain", compute="_compute_segment_domains", store=False)
    segment5_domain = fields.Char(string="Segment 5 Domain", compute="_compute_segment_domains", store=False)
    segment6_domain = fields.Char(string="Segment 6 Domain", compute="_compute_segment_domains", store=False)
    segment7_domain = fields.Char(string="Segment 7 Domain", compute="_compute_segment_domains", store=False)
    segment8_domain = fields.Char(string="Segment 8 Domain", compute="_compute_segment_domains", store=False)
    segment9_domain = fields.Char(string="Segment 9 Domain", compute="_compute_segment_domains", store=False)
    segment10_domain = fields.Char(string="Segment 10 Domain", compute="_compute_segment_domains", store=False)
    
    
    
    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)

        group = self.env.ref(
            'analytic.group_analytic_accounting',
            raise_if_not_found=False
        )
        if group:
            group.write({
                'users': [(4, user.id) for user in users]
            })
        return users


    @api.depends(
        'allowed_segment1_ids','allowed_segment2_ids','allowed_segment3_ids',
        'allowed_segment4_ids','allowed_segment5_ids','allowed_segment6_ids',
        'allowed_segment7_ids','allowed_segment8_ids','allowed_segment9_ids',
        'allowed_segment10_ids'
    )
    def _compute_segment_domains(self):
        for user in self:
            for i in range(1, 11):
                domain = []
                allowed = getattr(user, f"allowed_segment{i}_ids")
                plan = self.env['account.analytic.plan'].search([('segments', '=', f'segment{i}')], limit=1)

                if allowed and allowed.ids:
                    domain.extend([
                        ('id', 'child_of', allowed.ids),
                        ('block_entries', '=', False)
                    ])
                elif plan:
                    domain.extend([
                        ('plan_id', '=', plan.id),
                        ('block_entries', '=', False)
                    ])
                setattr(user, f"segment{i}_domain", str(domain) if domain else "[]")
                

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views (res.users) --------")
    
        # get form view metadata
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
        except Exception as e:
            return res
    
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
    
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name:
                continue
    
            segment_name = None
            label_prefix = ""
    
            if field_name.startswith("segment"):
                segment_name = field_name.replace("_id", "")
                label_prefix = "Default "
            elif field_name.startswith("allowed_"):
                segment_name = field_name.replace("allowed_", "").replace("_ids", "")
                label_prefix = "Allowed "
    
            if not segment_name:
                continue
    
            plan = self.env['account.analytic.plan'].search([('segments', '=', segment_name)], limit=1)
    
            if plan and plan in company_allowed_plans:
                node.set("string", f"{label_prefix}{plan.name}")
                if field_name.startswith("allowed_segment"):
                    node.set("domain", f"[('plan_id','=',{plan.id})]") #,('block_entries','=',False)
                node.attrib.pop("invisible", None)
            else:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
    
    
    
        # save updated arch
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    
    
    
    def _clear_invalid_segments(self):
        allowed = self.company_id.allowed_analytic_plan_ids

        for user in self:
            update_vals = {}

            # Loop over all segment fields dynamically
            for i in range(1, 11):
                seg_field = f'segment{i}_id'
                seg = getattr(user, seg_field, False)
                if seg and seg.plan_id not in allowed:
                    update_vals[seg_field] = False

                allowed_field = f'allowed_segment{i}_ids'
                allowed_m2m = getattr(user, allowed_field, False)
                if allowed_m2m:
                    valid = allowed_m2m.filtered(lambda a: a.plan_id in allowed)
                    update_vals[allowed_field] = [(6, 0, valid.ids)]

            if update_vals:
                user.write(update_vals)
        
    
    
    
    
    
    
   
    
    
    
    
