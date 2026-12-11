# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Sale Order Product Availability Inline",
    "version": "18.0.1.0.2",
    "summary": "Show product availability in sales order line product drop-down",
    "description": """ This module displays the free quantity of each product,
    together with its unit of measure, directly inside the product drop-down
    of the sales order lines, so that the user can check availability for the
    order warehouse without leaving the order form.
    """,
    "category": "Sales Management",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "sale_stock",
        "tbip_base_view_inheritance_extension",
    ],
    "data": [
        "views/sale_views.xml",
    ],
    "images": "tbip_account_base/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
