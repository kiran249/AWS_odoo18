from odoo import models, fields, api,_
from lxml import etree
import json
from odoo.exceptions import ValidationError


class BillType(models.Model):
    _name = 'bill.type'
    _description = 'Bill Type'
    _rec_name = 'display_name'
    _order = 'bill_type'

    bill_type = fields.Selection([
        ('advance_bill', 'Advance Bill'),
        ('contract_advance_bill', 'Vendor Advance Bill'),
        ('contract_bill', 'Vendor Bill'),
        ('payroll_bill', 'Salary Bill '),
        ('pension_bill', 'Pension Bill '),
        ('off_budget_bill', 'Off Budget Bill '),
        ('contingent_liability_bill', 'Contingent Liability Bill '),
    ], string="Bill Type", required=True)

    code = fields.Char(string="Code")
    name = fields.Char(string='Bill Type',translate=True)
    display_name = fields.Char(
        compute='_compute_display_name',
        store=True
    )
    segment1 = fields.Many2one('account.analytic.account',)
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')


    @api.constrains('bill_type', 'code')
    def _check_unique_bill_type_and_code(self):
        for rec in self:
            if self.search_count([
                ('id', '!=', rec.id),
                ('bill_type', '=', rec.bill_type)
            ]):
                raise ValidationError(_("A record with this Bill Type already exists."))

            if rec.code and self.search_count([
                ('id', '!=', rec.id),
                ('code', '=ilike', rec.code.strip())
            ]):
                raise ValidationError(_("A record with this Code already exists."))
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
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode("utf-8"))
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

                # Hide segments that are not enabled for the company
                if not plan or plan not in company_allowed_plans:
                    node.set("invisible", "1")

                    if view_type == "list":
                        node.set("column_invisible", "1")

                    try:
                        modifiers = json.loads(node.get("modifiers") or "{}")
                    except Exception:
                        modifiers = {}

                    modifiers["invisible"] = True

                    if view_type == "list":
                        modifiers["column_invisible"] = True

                    node.set("modifiers", json.dumps(modifiers))
                    continue

                # Set segment label
                node.set("string", plan.name or field_name.capitalize())

                # Apply user domain
                allowed_field = f"allowed_{field_name}_ids"
                allowed_values = getattr(
                    user,
                    allowed_field,
                    self.env["account.analytic.account"],
                )

                allowed_ids = allowed_values.ids

                if allowed_ids:
                    node.set(
                        "domain",
                        f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]",
                    )
                else:
                    node.set(
                        "domain",
                        f"[('plan_id','=',{plan.id}),('block_entries','=',False)]",
                    )

            view_meta["arch"] = etree.tostring(arch, encoding="unicode")

        return res
    @api.depends('bill_type', 'code')
    def _compute_display_name(self):
        selection_dict = dict(self._fields['bill_type'].selection)

        for rec in self:
            bill_name = selection_dict.get(rec.bill_type, '')

            if rec.code:
                rec.display_name = f"[{rec.code}] {bill_name}"
            else:
                rec.display_name = bill_name


                