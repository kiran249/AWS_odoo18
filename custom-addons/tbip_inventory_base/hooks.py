# -*- coding: utf-8 -*-
from odoo import api, SUPERUSER_ID


def _get_or_create_adjustment_type(env):
    """Create (or update) the Stock Adjustment operation type with valid,
    dynamically-resolved warehouse and locations, and register its xml id
    as tbip_inventory_base.picking_type_adjustment."""
    IMD = env["ir.model.data"]
    PickingType = env["stock.picking.type"]

    existing = env.ref(
        "tbip_inventory_base.picking_type_adjustment", raise_if_not_found=False
    )

    warehouse = env["stock.warehouse"].search(
        [("company_id", "=", env.company.id)], limit=1
    ) or env["stock.warehouse"].search([], limit=1)

    inventory_loc = env.ref(
        "stock.location_inventory", raise_if_not_found=False
    ) or env["stock.location"].search([("usage", "=", "inventory")], limit=1)

    sequence = env.ref(
        "tbip_inventory_base.seq_picking_adjustment", raise_if_not_found=False
    ) or env["ir.sequence"].search(
        [("code", "=", "stock.picking.adjustment")], limit=1
    )

    src = (
        warehouse.lot_stock_id
        if warehouse
        else env["stock.location"].search([("usage", "=", "internal")], limit=1)
    )
    dest = inventory_loc or src

    vals = {
        "name": "Stock Adjustment",
        "code": "internal",
        "sequence_code": "ADJ",
        "is_adjustment": True,
        "default_location_src_id": src.id if src else False,
        "default_location_dest_id": dest.id if dest else False,
        "adjustment_location_id": inventory_loc.id if inventory_loc else False,
    }
    if warehouse:
        vals["warehouse_id"] = warehouse.id
    if sequence:
        vals["sequence_id"] = sequence.id

    if existing:
        existing.write(vals)
        pt = existing
    else:
        pt = PickingType.create(vals)
        IMD.create(
            {
                "name": "picking_type_adjustment",
                "module": "tbip_inventory_base",
                "model": "stock.picking.type",
                "res_id": pt.id,
                "noupdate": True,
            }
        )
    return pt


def post_init_hook(env_or_cr, registry=None):
    # Odoo 18 calls post_init_hook(env); older versions call (cr, registry).
    if hasattr(env_or_cr, "cr"):
        env = env_or_cr
    else:
        env = api.Environment(env_or_cr, SUPERUSER_ID, {})
    _get_or_create_adjustment_type(env)
