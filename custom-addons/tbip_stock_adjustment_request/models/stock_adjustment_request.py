# -*- coding: utf-8 -*-
import json

from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class StockAdjustmentRequest(models.Model):
    _name = "stock.adjustment.request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Stock Adjustment Request"
    _order = "id desc"
    _rec_name = "name"

    # ---- Header / workflow ----
    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _("New"),
        tracking=True,
    )
    date = fields.Date(
        string="Adjustment Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    responsible_id = fields.Many2one(
        "res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        tracking=True,
    )
    note = fields.Text(string="Notes")

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        copy=False,
    )
    applied = fields.Boolean(
        string="Stock Applied", default=False, copy=False, readonly=True
    )

    line_ids = fields.One2many(
        "stock.adjustment.request.line",
        "request_id",
        string="Adjustment Lines",
        copy=True,
    )
    line_count = fields.Integer(compute="_compute_line_count")

    # ---- Segments (ImpactPRO analytic segment pattern) ----
    segment1 = fields.Many2one("account.analytic.account", string="Segment 1")
    segment2 = fields.Many2one("account.analytic.account", string="Segment 2")
    segment3 = fields.Many2one("account.analytic.account", string="Segment 3")
    segment4 = fields.Many2one("account.analytic.account", string="Segment 4")
    segment5 = fields.Many2one("account.analytic.account", string="Segment 5")
    segment6 = fields.Many2one("account.analytic.account", string="Segment 6")
    segment7 = fields.Many2one("account.analytic.account", string="Segment 7")
    segment8 = fields.Many2one("account.analytic.account", string="Segment 8")
    segment9 = fields.Many2one("account.analytic.account", string="Segment 9")
    segment10 = fields.Many2one("account.analytic.account", string="Segment 10")

    @api.depends("line_ids")
    def _compute_line_count(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)

    # ---- Reference sequence ----
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "stock.adjustment.request"
                ) or _("New")
        return super().create(vals_list)

    # ---- Submission validations ----
    def _check_ready_for_submission(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError(
                    _("Add at least one adjustment line before submitting.")
                )
            for line in rec.line_ids:
                if not line.product_id:
                    raise UserError(_("Every line must have a product."))
                if not line.location_id:
                    raise UserError(_("Every line must have a location."))
                if line.quantity <= 0:
                    raise UserError(
                        _("Line for %s must have a quantity greater than zero.")
                        % line.product_id.display_name
                    )
                if (
                    line.adjustment_type == "decrease"
                    and line.quantity > line.current_qty
                ):
                    raise UserError(
                        _(
                            "Cannot decrease %(prod)s by %(qty)s; only %(avail)s "
                            "available at %(loc)s."
                        )
                        % {
                            "prod": line.product_id.display_name,
                            "qty": line.quantity,
                            "avail": line.current_qty,
                            "loc": line.location_id.display_name,
                        }
                    )
                if line.exceeds_wastage_limit and not line.has_justification:
                    raise UserError(
                        _(
                            "Line for %s exceeds the wastage limit; a written "
                            "justification is required."
                        )
                        % line.product_id.display_name
                    )
        return True

    # ---- State transitions ----
    def action_submit(self):
        """Standalone submit (no tier module installed). The tier module
        overrides the workflow via request_validation()."""
        for rec in self:
            rec._check_ready_for_submission()
            if rec.state == "draft":
                rec.sudo().write({"state": "pending_approval"})
        return True

    def action_approve(self):
        for rec in self:
            if rec.state != "approved":
                rec.sudo().write({"state": "approved"})
                rec._apply_stock_adjustment()
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ["approved", "pending_approval"]:
                raise UserError(
                    _(
                        "Only requests in 'Approved' or 'Pending Approval' state "
                        "can be reset to draft."
                    )
                )
            rec.sudo().write({"state": "draft"})
        return True

    # ---- Core: apply the inventory change on approval ----
    def _apply_stock_adjustment(self):
        """Write the counted quantity on stock.quant for each line so Odoo
        posts the inventory delta at the target location."""
        Quant = self.env["stock.quant"].sudo()
        for rec in self:
            if rec.applied:
                continue
            for line in rec.line_ids:
                if line.adjustment_type == "increase":
                    new_qty = line.current_qty + line.quantity
                else:
                    new_qty = line.current_qty - line.quantity
                    if new_qty < 0:
                        raise UserError(
                            _(
                                "Applying %(prod)s would drive stock negative at "
                                "%(loc)s."
                            )
                            % {
                                "prod": line.product_id.display_name,
                                "loc": line.location_id.display_name,
                            }
                        )
                quant = Quant.with_context(inventory_mode=True).create(
                    {
                        "product_id": line.product_id.id,
                        "location_id": line.location_id.id,
                        "inventory_quantity": new_qty,
                    }
                )
                quant.action_apply_inventory()
            rec.applied = True
        return True

    # ---- Dynamic segment labels + domains (ported from asset module) ----
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        form_meta = res["views"].get("form")
        if not form_meta:
            return res
        arch_str = form_meta.get("arch")
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode("utf-8"))
        except Exception:
            return res

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue
            plan = self.env["account.analytic.plan"].search(
                [("segments", "=", field_name)], limit=1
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
            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f"allowed_{field_name}_ids"
            allowed_values = getattr(
                user, allowed_field, self.env["account.analytic.account"]
            )
            allowed_ids = allowed_values.ids
            if allowed_ids:
                node.set(
                    "domain",
                    f"[('id','child_of',{allowed_ids}),"
                    f"('block_entries','=',False)]",
                )
            else:
                node.set(
                    "domain",
                    f"[('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]",
                )
        form_meta["arch"] = etree.tostring(arch, encoding="unicode")
        return res
