from odoo import models,fields,api,_
from odoo.exceptions import ValidationError, AccessError
from lxml import etree
import json

class ResUsers(models.Model):
    # _inherit = "res.users"
    _name = "res.users"
    _inherit = ["res.users", "tier.validation"]
    
    
    user_delegation_ids=fields.One2many('user.delegation','user_id')
    need_delegation=fields.Boolean(string="Need Delegation",compute="_compute_need_delegation")
    
    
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

        user = self.env.user

        for o2m in arch.xpath("//field[@name='user_delegation_ids']"):
            
            if not self.env.user.has_group("tbip_user_delegation.group_allow_delegation"):
                try:
                    modifiers = json.loads(o2m.get("modifiers") or "{}")
                except Exception:
                    modifiers = {}
    
                modifiers["readonly"] = True
                o2m.set("readonly", "1")
                o2m.set("modifiers", json.dumps(modifiers))
            
            for node in o2m.xpath(".//field"):
                field_name = node.get("name")

                if not field_name or not field_name.startswith("segment"):
                    continue

                segment_name = field_name.replace("_id", "")
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', segment_name)],
                    limit=1
                )

                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    modifiers = json.loads(node.get("modifiers") or "{}")
                    modifiers.update({
                        "column_invisible": True,
                    })
                    node.set("modifiers", json.dumps(modifiers))
                    continue

                # Label
                node.set("string", plan.name)

                # allowed_field = f"allowed_{segment_name}_ids"
                # allowed_vals = getattr(user, allowed_field, self.env['account.analytic.account'])
                #
                # if allowed_vals:
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_vals.ids}),('block_entries','=',False)]"
                #     )
                # else:
                #     node.set(
                #         "domain",
                #         f"[('plan_id','=',{plan.id}),('block_entries','=',False)]"
                #     )

        # save updated arch
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        tree_meta = res['views'].get('list')
        if tree_meta and tree_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(tree_meta['arch'].encode('utf-8'))
            except Exception:
                return res

            company = self.env.company

            for btn in tree_arch.xpath("//header/button"):
                btn_name = btn.get("name")

                if btn_name == "action_payment_validate_tier":
                    if company.mass_validate_label:
                        btn.set("string", company.mass_validate_label)

                elif btn_name == "action_payment_reject_tier":
                    if company.mass_reject_label:
                        btn.set("string", company.mass_reject_label)

            tree_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')
            
        return res
    
    def _get_validation_exceptions(self, extra_domain=None, add_base_exceptions=True):
        res = super()._get_validation_exceptions(extra_domain, add_base_exceptions)
        # we need to exclude amount_total,
        # otherwise editing manually the values on lines dirties the field at onchange
        # since it's not in readonly because readonly="not(review_ids)", it's then
        # sent at save, and will override the values set by the user
        # The other exclusions are needed to be able to generate the pdf
        # and send the invoice by email
        am_exceptions = [
            "user_delegation_ids",
    
    
        ]
        return res + am_exceptions
    
    
    

    
    
    def write(self, vals):
        user = self.env.user
    
        if user.has_group('base.group_system'):
            return super().write(vals)
           
        allowed_fields = {'user_delegation_ids', 'state'}
        if self == user and set(vals.keys()).issubset(allowed_fields):
            return super(ResUsers, self.sudo()).write(vals)
    
        return super().write(vals)
    
    
    
    def _compute_need_delegation(self):
        has_group = self.env.user.has_group(
            'tbip_user_delegation.group_allow_delegation'
        )
        for rec in self:
            rec.need_delegation = has_group
    
    
class UserDelegation(models.Model):
    _name="user.delegation"
    _description="User Delegation"
    
    
    user_id=fields.Many2one('res.users',string="User",index=True)
    sequence=fields.Integer(default=10)
    sl_no=fields.Integer(string="Sl No.",compute="_compute_sl_no",store=True)
    model_id=fields.Many2one('ir.model',string="Model")
    definition_domain = fields.Char()
    delegated_review_ids = fields.One2many(
        'tier.review',
        'delegation_id',
        string="Delegated Approvals",
        readonly=True,
    )
    model = fields.Char(related="model_id.model", index=True, store=True,string="Models")
    delegate_to_user_id=fields.Many2one('res.users',string="Delegate To",index=True)
    date_from=fields.Datetime(string="Date From",index=True)
    date_to=fields.Datetime(string="Date To",index=True)
    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')
    model_domain = fields.Char(compute="_compute_model_domain",store=False)
    user_domain = fields.Char(compute="_compute_user_domain",store=False)
    need_delegation=fields.Boolean(related="user_id.need_delegation")
    
    
    segment1_domain = fields.Char(compute='_compute_segment_domains')
    segment2_domain = fields.Char(compute='_compute_segment_domains')
    segment3_domain = fields.Char(compute='_compute_segment_domains')
    segment4_domain = fields.Char(compute='_compute_segment_domains')
    segment5_domain = fields.Char(compute='_compute_segment_domains')
    segment6_domain = fields.Char(compute='_compute_segment_domains')
    segment7_domain = fields.Char(compute='_compute_segment_domains')
    segment8_domain = fields.Char(compute='_compute_segment_domains')
    segment9_domain = fields.Char(compute='_compute_segment_domains')
    segment10_domain = fields.Char(compute='_compute_segment_domains')
    document = fields.Binary(string="Document")
    
    
    
    
    
    
    @api.depends('user_id')
    def _compute_segment_domains(self):
        for rec in self:
            user = rec.user_id
    
            if not user:
                for i in range(1, 11):
                    setattr(
                        rec,
                        f'segment{i}_domain',
                        json.dumps([('id', '=', False)])
                    )
                continue
    
            
            has_any_allowed = any(
                getattr(user, f'allowed_segment{i}_ids')
                for i in range(1, 11)
            )
    
            for i in range(1, 11):
                domain_field = f'segment{i}_domain'
                allowed_field = f'allowed_segment{i}_ids'
                allowed_records = getattr(user, allowed_field)
    
                if not has_any_allowed:
                    domain = [
                        ('block_entries', '=', False)
                    ]
                else:
                    if allowed_records:
                        domain = [
                            ('id', 'child_of', allowed_records.ids),
                            ('block_entries', '=', False)
                        ]
                    else:
                        domain = [('id', '=', False)]
    
                setattr(rec, domain_field, json.dumps(domain))



    
    
    @api.depends(
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10'
    )
    def _compute_model_domain(self):
        for rec in self:
            domain = "[('id', '=', False)]"
    
            definition_domain = []
            for i in range(1, 11):
                seg = getattr(rec, f'segment{i}')
                if seg:
                    definition_domain.append((f'segment{i}', '=', seg.id))
                else:
                    definition_domain.append((f'segment{i}', '=', False))
    
            definitions = self.env['tier.definition'].search(definition_domain)
            model_ids = definitions.mapped('model_id').ids
    
            if model_ids:
                domain = str([('id', 'in', model_ids)])
    
            rec.model_domain = domain
            
            

    
    @api.depends(
    'user_id','model_id',
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10'
    )
    def _compute_user_domain(self):
        for rec in self:
            domain = "[('id', '=', False)]"
    
            if not rec.model_id:
                rec.user_domain = domain
                continue
    
            definitions = self.env['tier.definition'].search([
                ('model_id', '=', rec.model_id.id)
            ])
    
            model_user_ids = list(set(
                definitions.mapped('reviewer_id').ids +
                definitions.mapped('review_escalation_ids.user_id').ids
            ))
    
            if not model_user_ids:
                rec.user_domain = domain
                continue
    
            users = self.env['res.users'].browse(model_user_ids)            
            segment_fields = [f'segment{i}' for i in range(1, 11)]
            has_any_segment = any(getattr(rec, seg) for seg in segment_fields)
               
            if has_any_segment:
                users = users.filtered(
                    lambda u: all(
                        (                           
                            not getattr(u, f'allowed_segment{i}_ids')
                            or getattr(rec, f'segment{i}').id in
                               getattr(u, f'allowed_segment{i}_ids').ids
                        )
                        for i in range(1, 11)
                        if getattr(rec, f'segment{i}')
                    )
                )
                
            parent_user_id = rec.user_id._origin.id
            if parent_user_id:
                users = users.filtered(lambda u: u.id != parent_user_id)
    
            
            if rec.user_id:  
                sibling_lines = rec.user_id.user_delegation_ids.filtered(
                    lambda l: l.id != rec._origin.id
                              and l.model_id.id == rec.model_id.id
                              and l.delegate_to_user_id.id
                )
                already_selected_ids = sibling_lines.mapped('delegate_to_user_id').ids
                users = users.filtered(lambda u: u.id not in already_selected_ids)
            # ────────────────────────────────────────────────────────────
    
            if users:
                domain = str([('id', 'in', users.ids)])
    
            rec.user_domain = domain
            
            
            
            


            
            
    

    
    def action_open_delegation_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'User Delegation',
            'res_model': 'user.delegation',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    
    @api.constrains(
    'date_from', 'date_to', 'user_id', 'model_id','delegate_to_user_id',
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10'
    )
    def _check_date_conflict(self):
        for rec in self:
            if rec.user_id and rec.delegate_to_user_id and rec.user_id == rec.delegate_to_user_id:
                raise ValidationError(
                    _("You cannot delegate approvals to the same user.")
                )
            
            if rec.date_from >= rec.date_to:
                raise ValidationError(_("From Date must be earlier than Date To."))
    
            domain = [
                ('id', '!=', rec.id),
                ('user_id', '=', rec.user_id.id),
                ('model_id', '=', rec.model_id.id),
                ('date_from', '<', rec.date_to),
                ('date_to', '>', rec.date_from),
            ]
    
            
            for i in range(1, 11):
                segment = getattr(rec, f'segment{i}')
                if segment:
                    domain.append((f'segment{i}', '=', segment.id))
                else:
                    domain.append((f'segment{i}', '=', False))
    
            if self.search_count(domain):
                raise ValidationError(
                    _("Delegations are conflicting with an existing one!")
                )
                
                
            escalation_conflict = self.env['user.delegation'].search_count([
                ('user_id', '=', rec.delegate_to_user_id.id),   
                ('delegate_to_user_id', '=', rec.user_id.id),   
                ('model_id', '=', rec.model_id.id),
                ('date_from', '<', rec.date_to),
                ('date_to', '>', rec.date_from),
            ])
    
            if escalation_conflict:
                raise ValidationError(_(
                    "Delegation not allowed because an active escalation "
                    "already exists between these users for this period."
                ))
                
                
                
                
           
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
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
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            # allowed_field = f'allowed_{field_name}_ids'
            # allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            # allowed_ids = allowed_values.ids
            #
            # if allowed_ids:
            #     node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            # else:
            #     node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res
            

    
    @api.depends('user_id', 'user_id.user_delegation_ids.sequence')
    def _compute_sl_no(self):
        for record in self:
            if not record.user_id:
                record.sl_no = 0
                continue
    
            lines = record.user_id.user_delegation_ids.sorted('sequence')   
            for index, line in enumerate(lines, start=1):
                line.sl_no = index
                
    
    def _compute_edit_delegate_bool(self):
        has_group = self.env.user.has_group(
            'tbip_user_delegation.group_allow_delegation'
        )
        for rec in self:
            rec.edit_delegate_bool = has_group
                
    
    

                
                
   

    
    


    
    
   

    
    
    
    