# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Stamp and Valuable Document Management",
    "version": "18.0.0.0.9",
    "summary": "Maintenance of Stamps and Valuable Documents, built on native Odoo Inventory",
    "description": """
        ImpactPRO Stamp and Valuable Document Management
        ================================================

        The ImpactPRO Stamp and Valuable Document Management module provides an
        end-to-end solution for maintaining, tracking, and controlling the stock of
        fiscal stamps and other valuable legal documents.

        Key Features:
        -------------
        - Procurement and acquisition of stamps and valuable documents.
        - Maintenance of stamp and valuable document stock in Inventory.
        - Tracking of individual stamps through unique serial numbers.
        - Management of sequential stamp numbers using serial ranges.
        - Internal transfer of stamps between inventory locations.
        - Issue of stamps and valuable documents based on serial number ranges.
        - Sale and delivery of stamps based on specified serial number ranges.
        - Tracking of stock quantity and the corresponding serial number ranges.
        - Maintaining traceability of stamps throughout their inventory lifecycle.

        The module provides centralized visibility and control over stamp stock,
        ensuring that the quantity, location, and serial-number ranges of stamps and
        valuable documents can be accurately tracked throughout their lifecycle.
    """,
    'category': 'Tools',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    "depends": ["stock", "purchase", "sale", "tbip_stock_interwarehouse_transfer", "tbip_inventory_base"],
    "data": [
        "security/ir.model.access.csv",
        "data/product_category_data.xml",
        "views/product_views.xml",
        "views/stock_lot_views.xml",
        "views/stock_picking_views.xml",
        "views/sale_order_views.xml",
        "views/stock_interwarehouse_transfer_views.xml",
        "wizards/stamp_cancel_wizard_views.xml",
    ],
    'images': "tbip_stamp_maintenance/static/description/icon.png",
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}