# Copyright 2017 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from lxml import etree
import json

class TierDefinition(models.Model):
    _name = "tier.definition"
    _description = "Tier Definition"

    @api.model
    def _get_default_name(self):
        return self.env._("New Tier Validation")

    @api.model
    def _get_tier_validation_model_names(self):
        res = []
        return res

    name = fields.Char(
        string="Description",
        required=True,
        default=lambda self: self._get_default_name(),
        translate=True,
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Referenced Model",
        domain=lambda self: [("model", "in", self._get_tier_validation_model_names())],
    )
    model = fields.Char(related="model_id.model", index=True, store=True)
    review_type = fields.Selection(
        string="Validated by",
        default="individual",
        selection=[
            ("individual", "Specific user"),
            ("group", "Any user in a specific group"),
            ("field", "Field in related record"),
        ],
    )
    allow_write_for_reviewer = fields.Boolean(
        string="Allow Write For Reviewers",
        default=False,
    )
    reviewer_id = fields.Many2one(
    comodel_name="res.users",
    string="Reviewer")
    
    reviewer_domain = fields.Char(compute='_compute_reviewer_domain',store=False)
    
    reviewer_group_id = fields.Many2one(
        comodel_name="res.groups", string="Reviewer group"
    )
    reviewer_field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Reviewer field",
        domain="[('id', 'in', valid_reviewer_field_ids)]",
    )
    valid_reviewer_field_ids = fields.One2many(
        comodel_name="ir.model.fields",
        compute="_compute_domain_reviewer_field",
    )
    definition_type = fields.Selection(
        string="Definition", selection=[("domain", "Domain")], default="domain"
    )
    definition_domain = fields.Char()
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    notify_on_create = fields.Boolean(
        string="Notify Reviewers on Creation",
        help="If set, all possible reviewers will be notified by email when "
        "this definition is triggered.",
    )
    notify_on_pending = fields.Boolean(
        string="Notify Reviewers on reaching Pending",
        help="If set, all possible reviewers will be notified by email when "
        "this status is reached."
        "Usefull in an Approve by sequence scenario. "
        "An notification request to review is sent out when it's their turn to review.",
    )
    notify_on_accepted = fields.Boolean(
        string="Notify Reviewers on Accepted",
        help="If set, reviewers will be notified by email when a review related "
        "to this definition is accepted.",
    )
    notify_on_rejected = fields.Boolean(
        string="Notify Reviewers on Rejected",
        help="If set, reviewers will be notified by email when a review related "
        "to this definition is rejected.",
    )
    notify_on_restarted = fields.Boolean(
        string="Notify Reviewers on Restarted",
        help="If set, reviewers will be notified by email when a reviews related "
        "to this definition are restarted.",
    )
    has_comment = fields.Boolean(string="Comment", default=False)
    notify_reminder_delay = fields.Integer(
        string="Send reminder message on pending reviews",
        help="Number of days after which a message must be posted to remind about "
        "pending validation  (0 = no reminder)",
    )
    approve_sequence = fields.Boolean(
        string="Approve by sequence",
        default=False,
        help="Approval order by the specified sequence number",
    )
    approve_sequence_bypass = fields.Boolean(
        help="Bypassed (auto validated), if previous tier was validated "
        "by same reviewer",
    )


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
    
    tag_ids = fields.Many2many(
        'tier.definition.tags',
        string='Apply On'
    )
    
    sequence = fields.Integer(default=1)
    validate_button_label = fields.Char(string="Approve Label",translate=True)
    reject_button_label = fields.Char(string="Reject Label",translate=True)
    # forward_button_label = fields.Char(string="Forward Label",translate=True)
    # return_button_label = fields.Char(string="Return Label",translate=True)
    
    segment_required = fields.Boolean(string="Segment Required",compute="_compute_segment_required",store=False)
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")

        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids

        # ✅ Handle both form and list views
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get('arch')
            if not arch_str:
                continue

            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue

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

           
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    
    
    
    
    @api.depends('reviewer_id')
    def _compute_segment_domains(self):
        for rec in self:
            user = rec.reviewer_id or self.env.user
            has_any_restriction = user and any(
                getattr(user, f'allowed_segment{i}_ids', False)
                for i in range(1, 11)
            )
    
            for i in range(1, 11):
                domain_field = f'segment{i}_domain'
                allowed_field = f'allowed_segment{i}_ids'
    
                if not user:
                    setattr(rec, domain_field, json.dumps([('id', '=', False)]))
                    continue
    
                allowed_records = getattr(user, allowed_field, False)
    
                if allowed_records:
                    domain = [
                        ('id', 'child_of', allowed_records.ids),
                        ('block_entries', '=', False),
                    ]
                elif has_any_restriction:
                    domain = [('id', '=', False)]
                else:
                    domain = [
                        ('plan_id.segments', '=', f'segment{i}'),
                        ('block_entries', '=', False),
                    ]
    
                setattr(rec, domain_field, json.dumps(domain))



    
    
    
    def copy(self, default=None):
        self.ensure_one()
        default = dict(default or {})

        base_name = self.name
        existing_copies = self.search([
            ('name', '=like', f"{base_name} (Copy%")
        ])

        if not existing_copies:
            new_name = f"{base_name} (Copy)"
        else:
            new_name = f"{base_name} (Copy {len(existing_copies) + 1})"
            
        default['name'] = new_name
        return super(TierDefinition, self).copy(default)
    
    
    
    
    def _tier_exception_models(self):
        return set()
    
    @api.depends('model_id')
    def _compute_segment_required(self):
        models_not_required = self._tier_exception_models()
        for rec in self:
            if rec.model_id and rec.model_id.model in models_not_required:
                rec.segment_required = False
            else:
                rec.segment_required = True
    
    


    @api.onchange("review_type")
    def onchange_review_type(self):
        self.reviewer_id = None
        self.reviewer_group_id = None

    @api.depends("review_type", "model_id")
    def _compute_domain_reviewer_field(self):
        models = self.mapped("model")
        IrModelFields = self.env["ir.model.fields"].sudo()
        valid_reviewer_fields = dict(
            IrModelFields._read_group(
                domain=[("model", "in", models), ("relation", "=", "res.users")],
                groupby=["model"],
                aggregates=["id:array_agg"],
            )
        )
        for rec in self:
            rec.valid_reviewer_field_ids = valid_reviewer_fields.get(
                rec.model, IrModelFields
            )

    def _get_review_needing_reminder(self):
        """Return all the reviews that have the reminder setup."""
        self.ensure_one()
        if not self.notify_reminder_delay:
            return self.env["tier.review"]
        review_date = fields.Datetime.subtract(
            fields.Datetime.now(), days=self.notify_reminder_delay
        )
        return self.env["tier.review"].search(
            [
                ("definition_id", "=", self.id),
                ("status", "in", ["waiting", "pending"]),
                "|",
                "&",
                ("create_date", "<", review_date),
                ("last_reminder_date", "=", False),
                ("last_reminder_date", "<", review_date),
            ],
            limit=1,
        )

    def _cron_send_review_reminder(self):
        definition_with_reminder = self.env["tier.definition"].search(
            [("notify_reminder_delay", ">", 0)]
        )
        for record in definition_with_reminder:
            review_to_remind = record._get_review_needing_reminder()
            if review_to_remind:
                review_to_remind._send_review_reminder()
                
    
    
    
    @api.depends(
    'model_id',
    'segment1', 'segment2', 'segment3', 'segment4', 'segment5',
    'segment6', 'segment7', 'segment8', 'segment9', 'segment10'
    )
    def _compute_reviewer_domain(self):
        for rec in self:
            base_domain = [
                ('state', '=', 'active'),
                ('sub_status_id.status_type', '=', 'active'),
            ]
    
            if not rec.model_id:
                rec.reviewer_domain = str([
                    '|',
                    ('login', '=', 'admin'),
                    '&',
                    *base_domain
                ])
                continue
    
            model_name = rec.model_id.model
    
            users = self.env['res.users'].search(base_domain)
            users = users.filtered(
                lambda u:
                    self.env[model_name].with_user(u)
                    .check_access_rights('read', raise_exception=False)
                    and self.env[model_name].with_user(u)
                    .check_access_rights('write', raise_exception=False)
            )
    
            
            segment_fields = [f'segment{i}' for i in range(1, 11)]
            has_any_segment = any(getattr(rec, seg) for seg in segment_fields)
    
            
            if has_any_segment:
                users = users.filtered(
                    lambda u: (
                        u.login == 'admin'
                        or all(
                            (
                                getattr(rec, seg).id in
                                self.env['account.analytic.account'].search([
                                    ('id', 'child_of',
                                     getattr(u, f'allowed_{seg}_ids').ids)
                                ]).ids
                                if getattr(rec, seg)
                                else not getattr(u, f'allowed_{seg}_ids')
                            )
                            for seg in segment_fields
                        )
                    )
                )
    
            
            admin = self.env.ref('base.user_admin', raise_if_not_found=False)
            if admin:
                users |= admin
    
            rec.reviewer_domain = str(
                [('id', 'in', users.ids)] if users else [('id', '=', False)]
            )




