# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Sale Invoice Policy",
    "version": "18.0.1.1.2",
    "summary": "Let the user choose the invoice policy on the sale order",
    "description": """ This module adds an invoicing policy on the sale order
    itself, so that ordered or delivered quantities can be invoiced per order
    instead of relying only on the policy defined on each product. A company
    level default policy is available in the Sales settings.
    """,
    "category": "Sales Management",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "sale_stock",
        "tbip_base_partition",
    ],
    "data": [
        "views/res_config_settings_view.xml",
        "views/sale_view.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "images": "tbip_account_base/static/description/icon.png",
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
