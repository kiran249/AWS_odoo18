# -*- coding: utf-8 -*-
import json

from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", 'auth.document.mixin']

    # ---- Analytic segments on transfers (from source / to destination) ----
    from_segment1 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment2 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment3 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment4 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment5 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment6 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment7 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment8 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment9 = fields.Many2one('account.analytic.account',
                                    compute="_compute_transfer_segments", store=True)
    from_segment10 = fields.Many2one('account.analytic.account',
                                     compute="_compute_transfer_segments", store=True)
    to_segment1 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment2 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment3 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment4 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment5 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment6 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment7 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment8 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment9 = fields.Many2one('account.analytic.account',
                                  compute="_compute_transfer_segments", store=True)
    to_segment10 = fields.Many2one('account.analytic.account',
                                   compute="_compute_transfer_segments", store=True)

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
            if not field_name:
                continue
            if field_name.startswith('from_segment'):
                base_name = field_name[len('from_'):]
                is_to = False
            elif field_name.startswith('to_segment'):
                base_name = field_name[len('to_'):]
                is_to = True
            else:
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', base_name)], limit=1,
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
            node.set('string', plan.name or base_name.capitalize())
            if is_to:
                continue
            allowed_field = f'allowed_{base_name}_ids'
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

    @api.depends("location_id", "location_dest_id")
    def _compute_transfer_segments(self):
        for pick in self:
            src = pick.location_id
            dest = pick.location_dest_id
            for i in range(1, 11):
                fname = "segment%d" % i
                pick["from_segment%d" % i] = src[fname] if src else False
                pick["to_segment%d" % i] = dest[fname] if dest else False

    is_adjustment = fields.Boolean(
        related="picking_type_id.is_adjustment",
        store=True,
        string="Is Adjustment",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        pt = None
        if not res.get("picking_type_id") and self.env.context.get(
            "default_is_adjustment_menu"
        ):
            pt = self.env["stock.picking.type"].search(
                [("is_adjustment", "=", True)], limit=1
            )
            if pt:
                res["picking_type_id"] = pt.id
        elif res.get("picking_type_id"):
            pt = self.env["stock.picking.type"].browse(res["picking_type_id"])
        if pt and pt.is_adjustment:
            if not res.get("location_id"):
                res["location_id"] = (
                    pt.default_location_src_id.id
                    or (pt.warehouse_id.lot_stock_id.id if pt.warehouse_id else False)
                )
            if not res.get("location_dest_id"):
                res["location_dest_id"] = (
                    pt.default_location_dest_id.id
                    or pt.adjustment_location_id.id
                )
        return res

    def _seed_adjustment_locations(self, vals):
        """Ensure the required header locations are set for adjustment
        pickings, pulling defaults from the operation type."""
        pt_id = vals.get("picking_type_id")
        if not pt_id:
            return vals
        pt = self.env["stock.picking.type"].browse(pt_id)
        if not pt.is_adjustment:
            return vals
        if not vals.get("location_id"):
            vals["location_id"] = (
                pt.default_location_src_id.id
                or (pt.warehouse_id.lot_stock_id.id if pt.warehouse_id else False)
            )
        if not vals.get("location_dest_id"):
            vals["location_dest_id"] = (
                pt.default_location_dest_id.id or pt.adjustment_location_id.id
            )
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._seed_adjustment_locations(vals)
            self._seed_adjustment_name(vals)
        return super().create(vals_list)

    def _seed_adjustment_name(self, vals):
        """Ensure adjustment pickings get a unique reference from the ADJ
        sequence, so they never fall back to '/' and collide on the
        unique(name, company_id) constraint."""
        pt_id = vals.get("picking_type_id")
        if not pt_id:
            return vals
        pt = self.env["stock.picking.type"].browse(pt_id)
        if not pt.is_adjustment:
            return vals
        if not vals.get("name") or vals.get("name") == "/":
            name = self.env["ir.sequence"].next_by_code(
                "stock.picking.adjustment"
            )
            if not name and pt.sequence_id:
                name = pt.sequence_id.next_by_id()
            if name:
                vals["name"] = name
        return vals

    def _check_adjustment_ready(self):
        for rec in self:
            if not rec.is_adjustment:
                continue
            moves = rec.move_ids_without_package
            if not moves:
                raise UserError(
                    _("Add at least one adjustment line before submitting.")
                )
            for move in moves:
                if not move.product_id:
                    raise UserError(_("Every line must have a product."))
                if not move.adjustment_location_id:
                    raise UserError(_("Every line must have a location."))
                    
                if move.adjustment_qty <= 0:
                    raise UserError(
                        _("Line for %s must have a quantity greater than zero.")
                        % move.product_id.display_name
                    )
                if move.exceeds_wastage_limit and not move.has_justification:
                    raise UserError(
                        _(
                            "Line for %s exceeds the wastage limit; a written "
                            "justification is required."
                        )
                        % move.product_id.display_name
                    )
        return True

    adjustment_applied = fields.Boolean(
        string="Adjustment Applied", default=False, copy=False, readonly=True
    )

    def action_adjustment_validate(self):
        """Requester's Validate step: allowed only once tier approval is
        complete (state == 'approved'). Posts the stock and marks the picking
        done. Approval alone never posts stock."""
        for rec in self:
            if not rec.is_adjustment:
                continue
            if rec.state != "approved":
                raise UserError(
                    _("Only approved adjustments can be validated.")
                )
            rec._apply_adjustment_picking()
            rec.adjustment_applied = True
            rec.state = "done"
        return True

    def _apply_adjustment_picking(self):
        """Post the stock delta reliably via stock.quant inventory mode -
        the same path Odoo's native Inventory Adjustment uses. This avoids
        the reservation/validation pipeline entirely."""
        Quant = self.env["stock.quant"].sudo()
        Lot = self.env["stock.lot"].sudo()
        for rec in self:
            if not rec.is_adjustment:
                continue
            for move in rec.move_ids_without_package:
                product = move.product_id
                location = move.adjustment_location_id
                if not product or not location:
                    continue
                tracking = product.tracking

                if tracking in ("lot", "serial") and move.adjustment_detail_ids:
                    for detail in move.adjustment_detail_ids:
                        lot = detail.lot_id
                        if not lot and detail.lot_name:
                            lot = Lot.create(
                                {
                                    "name": detail.lot_name,
                                    "product_id": product.id,
                                    "company_id": rec.company_id.id,
                                }
                            )
                        cur = Quant._gather(
                            product, location, lot_id=lot, strict=True
                        )
                        cur_qty = sum(cur.mapped("quantity"))
                        if move.adjustment_type == "increase":
                            new_qty = cur_qty + detail.quantity
                        else:
                            new_qty = cur_qty - detail.quantity
                        self._apply_quant(product, location, new_qty, lot=lot)
                else:
                    cur = Quant._gather(product, location)
                    cur_qty = sum(cur.mapped("quantity"))
                    if move.adjustment_type == "increase":
                        new_qty = cur_qty + move.adjustment_qty
                    else:
                        new_qty = cur_qty - move.adjustment_qty
                    self._apply_quant(product, location, new_qty)
        return True

    def _apply_quant(self, product, location, new_qty, lot=None, reference=None):
        """Set the counted quantity on a quant in inventory mode and apply it,
        posting the stock move to/from the inventory-adjustment location."""
        Quant = self.env["stock.quant"].sudo()
        vals = {
            "product_id": product.id,
            "location_id": location.id,
            "inventory_quantity": new_qty,
        }
        if lot:
            vals["lot_id"] = lot.id
        quant = Quant.with_context(inventory_mode=True).create(vals)
        StockMove = self.env["stock.move"].sudo()
        before = StockMove.search([("product_id", "=", product.id)]).ids
        quant.action_apply_inventory()
        if reference:
            new_moves = StockMove.search(
                [("product_id", "=", product.id), ("id", "not in", before)]
            )
            if new_moves:
                new_moves.write({"reference": reference})
                new_moves.move_line_ids.write({"reference": reference})
        return True


    def _check_pending_stock(self):
        Quant = self.env["stock.quant"].sudo()
        Move = self.env["stock.move"].sudo()
        for picking in self.filtered(lambda p: p.picking_type_code == "internal"):
            for move in picking.move_ids.filtered(
                lambda m: m.state not in ("done", "cancel")
            ):
                # Every other open transfer (pending, waiting, ready) holds stock
                other_moves = Move.search([
                    ("product_id", "=", move.product_id.id),
                    ("location_id", "=", move.location_id.id),
                    ("picking_id", "!=", picking.id),
                    ("picking_id.state", "not in", ("draft", "done", "cancel")),
                    ("state", "not in", ("done", "cancel")),
                ])
                committed = sum(other_moves.mapped("product_uom_qty"))
                on_hand = sum(
                    Quant._gather(move.product_id, move.location_id).mapped("quantity")
                )
                available = on_hand - committed
                if move.product_uom_qty > available:
                    raise UserError(_(
                        "Stock not available for %(product)s.\n"
                        "On hand: %(oh)s | Already committed: %(c)s (%(refs)s) | "
                        "Available: %(avail)s",
                        product=move.product_id.display_name,
                        oh=on_hand, c=committed,
                        refs=", ".join(other_moves.picking_id.mapped("name")),
                        avail=max(available, 0),
                    ))