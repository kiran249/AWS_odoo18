{
    "name": "ImpactPRO Monetary Formatter",
    "version": "18.0.0.7",
    "summary": "This module enables formatting odoo monetary fields based on the company currency default format display.",
    "description": """1. This module enables formatting odoo monetary fields based on the company currency default format display.
                      2. In List view and one2many records formatting will be applied for the fields only if widget="monetary" is added. 
            """,
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "category": "Technical",
    "depends": ["web", "base", "tbip_base"],
    "data": [
        "views/res_currency_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_monetary_formatter/static/src/js/monetary_format_service.js",
            "tbip_monetary_formatter/static/src/js/monetary_format_dropdown.js",
            "tbip_monetary_formatter/static/src/xml/monetary_format_dropdown.xml",
            "tbip_monetary_formatter/static/src/js/monetary_field_patch.js",
            "tbip_monetary_formatter/static/src/js/monetary_list_aggregate_patch.js",
        ],
    },
    "images": "/tbip_monetary_formatter/static/description/icon.png",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
