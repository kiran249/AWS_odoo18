# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Stock Adjustment Request",
    "version": "18.0.0.2",
    "summary": "Stock adjustment requests with segments and automatic quant update",
    "description": """
        Stock Adjustment Request
        ========================
        An adjustment request document where a user selects products and
        internal locations, sees the current on-hand quantity per location,
        and specifies whether to increase or decrease stock and by how much.

        On approval the stock is automatically adjusted at the relevant
        location via an inventory quant count.

    """,
    "category": "Inventory",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "stock",
    ],
    "images": "tbip_stock_adjustment_request/static/description/icon.png",
    "data": [
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/stock_adjustment_reason_data.xml",
        "views/stock_adjustment_reason_views.xml",
        "views/product_wastage_views.xml",
        "views/stock_adjustment_line_justification_wizard_views.xml",
        "views/stock_adjustment_request_views.xml",
        "views/stock_adjustment_menus.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
