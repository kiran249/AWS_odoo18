# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Inventory Base",
    "version": "18.0.1.0",
    "summary": "Location And Warehouse Segment Configuration With Product Wastage Limit And Adjustment Request Management.",
    "description": """
        
        Features Available in this Module:

        * Segment Configuration: Configure and manage segments for locations, warehouses, and Adjustment inventory operations.
        * Stock Adjustment Process: Manage stock adjustments through a dedicated adjustment operation, with support for increase/decrease adjustments, current on-hand quantities, adjustment reasons, justifications. The adjustment workflow follows a approval process from Draft to Pending to Approved, with approved adjustments posted through actual stock movements.
        * Product Wastage Configuration: Configure product-wise wastage limits and validate wastage quantities against the defined limits during stock adjustment.
        * Wastage Adjustment Requests: Provide a request and approval mechanism for adjustments exceeding the configured wastage limits, ensuring proper justification.
        * No Backorder Tracking Report
    """,
    "category": "Inventory",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "stock",
        "analytic",
        "tbip_base",
        "tbip_purchase_extension",
    ],
    "images": "tbip_inventory_base/static/description/icon.png",
    "data": [
        "security/ir.model.access.csv",
        "data/stock_picking_type_data.xml",
        "data/stock_adjustment_reason_data.xml",
        "views/stock_picking_type_views.xml",
        "views/stock_adjustment_reason_views.xml",
        "views/product_template_views.xml",
        "views/stock_warehouse_views.xml",
        "views/stock_location_views.xml",
        "views/stock_picking_views.xml",
        "views/stock_picking_segments_views.xml",
        "views/stock_adjustment_menus.xml",
        "views/stock_shortage_line_views.xml",
    ],
    "license": "AGPL-3",
    "post_init_hook": "post_init_hook",
    "installable": True,
    "auto_install": False,
    "application": True,
}
