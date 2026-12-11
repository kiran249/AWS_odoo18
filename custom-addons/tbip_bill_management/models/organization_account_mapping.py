from odoo import models, fields,api,_
from lxml import etree
from odoo.exceptions import ValidationError
import json
import re
SEGMENT_RE = re.compile(r"^segment\d+$")
def _segment_field_names(model):
    """segmentN many2one fields that actually exist on this model in this DB."""
    return sorted(
        name
        for name, field in model._fields.items()
        if SEGMENT_RE.match(name)
        and field.type == "many2one"
        and field.comodel_name == "account.analytic.account"
    )


def _revenue_depends(model):
    # resolved at registry load, so it only lists fields present in this DB
    return ["account_ids", *_segment_field_names(model)]

def _utilized_depends(model):
    return _segment_field_names(model)

class OrganizationAccountMapping(models.Model):
    _name = 'organization.account.mapping'
    _description = 'Technical Revenue Mapping'
    _rec_name = "name"
    _order = "id desc"

   
    name = fields.Char(
        string="Reference",
        readonly=True,
        copy=False,
        default=lambda self: _("New"),
    )
    segment1 = fields.Many2one('account.analytic.account',required=True,)
    segment2 = fields.Many2one('account.analytic.account')
    fiscal_year_id = fields.Many2one(
        "account.fiscal.year",
        string="Fiscal Year",
        required=True,
    )

    account_ids = fields.Many2many(
        'account.account',
        'organization_account_mapping_account_rel',
        'mapping_id',
        'account_id',
        string='Technical Revenue Accounts',
        domain="[('is_revenue', '=', True)]",
        required=True,
       
        
        
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True,
    )

    currency_id = fields.Many2one(
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )

    total_revenue = fields.Monetary(
        string='Total Revenue',
        compute='_compute_total_revenue',
        currency_field='currency_id',
        store=False,
    )

    utilized_amount = fields.Monetary(
        string="Utilized Revenue",
        compute="_compute_utilized_amount",
        currency_field="currency_id",
    )

    available_revenue = fields.Monetary(
        string="Available Revenue",
        compute="_compute_available_revenue",
        currency_field="currency_id",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        readonly=True,
        copy=False,
    )
    revenue_percentage = fields.Float(
    string="Allowed Percentage",
    default=100.0,
    required=True,
    help="Percentage of the available revenue that bills may use.",
    )

    allowed_revenue = fields.Monetary(
        string="Allowed Revenue",
        compute="_compute_allowed_revenue",
        currency_field="currency_id",
    )

    

    _sql_constraints = [
    (
        "organization_fiscal_year_unique",
        "unique(segment1, fiscal_year_id)",
        "Only one Technical Revenue Mapping can be configured for an Organization for the same Fiscal Year.",
    ),
    ] 
    
    @api.depends("available_revenue", "revenue_percentage")
    def _compute_allowed_revenue(self):
        for rec in self:
            rec.allowed_revenue = rec.available_revenue * rec.revenue_percentage

    @api.constrains("revenue_percentage")
    def _check_revenue_percentage(self):
        for rec in self:
            if not 0.0 <= rec.revenue_percentage <= 100.0:
                raise ValidationError(_("Allowed Percentage must be between 0 and 100."))
            
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "organization.account.mapping"
                ) or _("New")
        return super().create(vals_list)


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        for view_type in ["form", "list"]:
            view_meta = res["views"].get(view_type)
            if not view_meta:
                continue

            arch_str = view_meta.get("arch")
            if not arch_str:
                continue

            try:
                arch = etree.fromstring(
                    arch_str if isinstance(arch_str, bytes)
                    else arch_str.encode("utf-8")
                )
            except Exception:
                continue

            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue

                plan = self.env["account.analytic.plan"].search(
                    [("segments", "=", field_name)],
                    limit=1,
                )

                if not plan or plan not in company_allowed_plans:
                    node.set("invisible", "1")
                    try:
                        modifiers = json.loads(node.get("modifiers") or "{}")
                    except Exception:
                        modifiers = {}
                    modifiers["invisible"] = True
                    node.set("modifiers", json.dumps(modifiers))
                    continue

                # Rename segment1 -> Organization (or whatever the plan name is)
                node.set("string", plan.name)

                allowed_field = f"allowed_{field_name}_ids"
                allowed_accounts = getattr(
                    user,
                    allowed_field,
                    self.env["account.analytic.account"],
                )

                if allowed_accounts:
                    node.set(
                        "domain",
                        f"[('id','child_of',{allowed_accounts.ids}),('block_entries','=',False)]",
                    )
                else:
                    node.set(
                        "domain",
                        f"[('plan_id','=',{plan.id}),('block_entries','=',False)]",
                    )

            view_meta["arch"] = etree.tostring(arch, encoding="unicode")

        return res


    @api.depends("total_revenue", "utilized_amount")
    def _compute_available_revenue(self):
        for rec in self:
            rec.available_revenue = rec.total_revenue - rec.utilized_amount


    # @api.depends("segment1")
    # def _compute_utilized_amount(self):

    #     Move = self.env["account.move"]
    #     for rec in self:
    #         utilized = 0.0
    #         bills = Move.search([
    #             ("move_type", "=", "in_invoice"),
    #             ("state", "=", "posted"),
    #             ("segment1", "=", rec.segment1.id),
    #             ("bill_type", "=", "technical_revenue_bill"),
    #         ])
    #         for bill in bills:
    #             if bill.amount_total:
    #                 utilized += (
    #                     bill.amount_total
    #                     - bill.amount_residual
    #                 )
    #         rec.utilized_amount = utilized
    @api.depends(_utilized_depends)
    def _compute_utilized_amount(self):
        Move = self.env["account.move"]
        move_segment_fields = set(_segment_field_names(Move))

        for rec in self:
            rec.utilized_amount = 0.0
            if not rec.id:
                continue

            domain = [
                ("move_type", "=", "in_invoice"),
                ("state", "=", "posted"),
                ("bill_type", "=", "technical_revenue_bill"),
            ]

            has_segment = False
            for fname in _segment_field_names(rec):
                value = rec[fname]
                # only filled segments restrict the bills (Source of Fund is optional)
                if value and fname in move_segment_fields:
                    domain.append((fname, "=", value.id))
                    has_segment = True

            if not has_segment:
                continue

            
            bills = Move.search_fetch(domain, ["amount_total", "amount_residual"])
            rec.utilized_amount = sum(
                bill.amount_total - bill.amount_residual for bill in bills
            )

            
    @api.model
    def _get_source_of_fund_segment_field(self):
        plan = self.env['account.analytic.plan'].sudo().search(
            [('source_of_fund', '=', True)], limit=1)
        if not plan:
            raise ValidationError(_("No analytic plan is flagged as Source of Fund."))
        return plan.segments  


    def _get_segment_analytic_ids(self):
        """Analytic account ids from the segment fields that are filled on this record."""
        self.ensure_one()
        return {
            self[fname].id
            for fname in _segment_field_names(self)
            if self[fname]
        }

    @staticmethod
    def _line_matches_segments(distribution, required_ids):
        """True if any distribution key contains all the required analytic ids."""
        for key in (distribution or {}):
            key_ids = {int(a) for a in str(key).split(",") if a.strip()}
            if required_ids <= key_ids:
                return True
        return False

    @api.depends(_revenue_depends)
    def _compute_total_revenue(self):
        MoveLine = self.env["account.move.line"]
        for rec in self:
            rec.total_revenue = 0.0

            required_ids = rec._get_segment_analytic_ids() if rec.id else set()
            if not required_ids or not rec.account_ids:
                continue

            lines = MoveLine.search_fetch(
                [
                    ("account_id", "in", rec.account_ids.ids),
                    ("parent_state", "=", "posted"),
                ],
                ["balance", "analytic_distribution"],
            )
            rec.total_revenue = sum(
                line.balance
                for line in lines
                if rec._line_matches_segments(line.analytic_distribution, required_ids)
            )