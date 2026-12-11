from odoo import models, fields, api,_
from lxml import etree
import json
from odoo.exceptions import ValidationError



class ProcurementPlanProductApproved(models.Model):
    _name = "procurement.plan.product.approved"
    _description = "Procurement Plan Product Approved"
    
    
    
    
    plan_line_id= fields.Many2one('procurement.plan.line')
    sequence = fields.Integer(string="Sequence", default=1)
    product_segments_ids=fields.One2many('procurement.plan.segments.approved','product_approved_id')
    
    product_id = fields.Many2one(
        "product.product",
        string="Product"
    )

    procurement_method = fields.Many2one(
        "procurement.methods",
        string="Procurement Method"
    )

    objective = fields.Char()
    estimated_amount = fields.Float()
    
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id.id,
        required=True
    )

    estimated_amounts = fields.Monetary(
        string="Estimated Amounts",
        compute="_compute_estimated_amount",
        store=True
    )
    readonly_fields = fields.Boolean(
        related="plan_line_id.readonly_fields",
        store=False
    )

    segment1 = fields.Many2one('account.analytic.account', string="Segment 1" ,related="plan_line_id.segment1", store=True)
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2" ,related="plan_line_id.segment2", store=True)
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3" ,related="plan_line_id.segment3", store=True)
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4" ,related="plan_line_id.segment4", store=True)
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5" ,related="plan_line_id.segment5", store=True)
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6" ,related="plan_line_id.segment6", store=True)
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7" ,related="plan_line_id.segment7", store=True)
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8" ,related="plan_line_id.segment8", store=True)
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9" ,related="plan_line_id.segment9", store=True)
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10" ,related="plan_line_id.segment10", store=True)
    is_readonly=fields.Boolean(related="plan_line_id.is_readonly")

    @api.depends("product_segments_ids.est_total_amount")
    def _compute_estimated_amount(self):
        for rec in self:
            rec.estimated_amounts = sum(
                rec.product_segments_ids.mapped("est_total_amount")
            )

    # def add_details(self):
    #     self.ensure_one()
    #     return {
    #         "name": "Product Detail",
    #         "type": "ir.actions.act_window",
    #         "res_model": "procurement.plan.product.detail",
    #         "view_mode": "form",
    #         "res_id": self.id,
    #         "target": "current",
    #     }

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
                node.set("column_invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    
    
    def action_segments_approved(self):
        self.ensure_one()
        return {
            "name": "Products Approved",
            "type": "ir.actions.act_window",
            "res_model": "procurement.plan.product.approved",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }
    
    
   
    
    
    
    
    
class ProcurementPlanSegmentsApproved(models.Model):
    _name = "procurement.plan.segments.approved"
    _description = "Procurement Plan Segments Approved"
    
    
    
    product_approved_id = fields.Many2one("procurement.plan.product.approved",ondelete="cascade")
    sequence = fields.Integer(string="Sequence", default=1)
    segment2 = fields.Many2one("account.analytic.account", string="Segment 2", related="product_approved_id.plan_line_id.segment2", store=True)
    segment3 = fields.Many2one("account.analytic.account", string="Segment 3", related="product_approved_id.plan_line_id.segment3", store=True)
    segment4 = fields.Many2one("account.analytic.account", string="Segment 4", related="product_approved_id.plan_line_id.segment4", store=True)
    segment5 = fields.Many2one("account.analytic.account", string="Segment 5", related="product_approved_id.plan_line_id.segment5", store=True)
    segment6 = fields.Many2one("account.analytic.account", string="Segment 6", related="product_approved_id.plan_line_id.segment6", store=True)
    segment7 = fields.Many2one("account.analytic.account", string="Segment 7", related="product_approved_id.plan_line_id.segment7", store=True)
    segment8 = fields.Many2one("account.analytic.account", string="Segment 8", related="product_approved_id.plan_line_id.segment8", store=True)
    segment9 = fields.Many2one("account.analytic.account", string="Segment 9", related="product_approved_id.plan_line_id.segment9", store=True)
    segment10 = fields.Many2one("account.analytic.account", string="Segment 10", related="product_approved_id.plan_line_id.segment10", store=True)
    segment1 = fields.Many2one(
        "account.analytic.account",
        string="Segment 1",
        related="product_approved_id.plan_line_id.plan_id.segment1"
    )
    procurement_category = fields.Selection(
       related="product_approved_id.plan_line_id.category",
        string="Procurement Category"
    )

    date_from = fields.Date()
    date_to = fields.Date()

    budget_code_id = fields.Many2one('account.account', string="Budget Code")
    
    approved_budget_amount = fields.Monetary(string="Approved Budget Amount", currency_field="currency_id")
    lots = fields.Integer(string="Lots", default=1)
    est_unit_price = fields.Monetary(string="Est Unit Price", currency_field="currency_id")
    currency_id = fields.Many2one("res.currency", string="Currency", default=lambda self: self.env.company.currency_id.id)
    est_total_amount = fields.Monetary(string="Est Total Amount", compute="_compute_est_total", store=True)
    readonly_fields = fields.Boolean(related="product_approved_id.readonly_fields",store=False)
    is_readonly=fields.Boolean(related="product_approved_id.is_readonly")
    
    
    @api.depends("lots", "est_unit_price")
    def _compute_est_total(self):
        for rec in self:
            rec.est_total_amount = rec.lots * rec.est_unit_price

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
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
    




    
    
    @api.constrains(
    'product_approved_id',
    'date_from', 'date_to',
    'segment1','segment2','segment3','segment4','segment5',
    'segment6','segment7','segment8','segment9','segment10'
    )
    def _check_unique_segment_dates(self):
        for rec in self:
            if not rec.date_from or not rec.date_to:
                continue
    
            domain = [
                ('id', '!=', rec.id),
                ('product_approved_id', '=', rec.product_approved_id.id),
                ('date_from', '<=', rec.date_to),
                ('date_to', '>=', rec.date_from),
            ]
    
            for i in range(1, 11):
                seg = getattr(rec, f'segment{i}')
                domain.append(
                    (f'segment{i}', '=', seg.id if seg else False)
                )
    
            duplicate = self.search(domain, limit=1)
    
            if duplicate:
                raise ValidationError(_(
                    "Line already exists with the same Segments and Date Range."
                ))
                
    
    @api.constrains('est_total_amount', 'product_approved_id')
    def _check_budget_limit(self):
        for rec in self:
            line = rec.product_approved_id.plan_line_id
            if not line or not line.approved_budget_amount:
                continue
    
            total_amount = sum(
                line.product_approved_ids.mapped('product_segments_ids.est_total_amount')
            )
    
            if total_amount > line.approved_budget_amount:
                raise ValidationError(_(
                    "Amount (%.2f) exceeds the Approved Budget Amount (%.2f)."
                ) % (total_amount, line.approved_budget_amount))
    
