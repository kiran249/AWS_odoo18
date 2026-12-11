# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Parent Account (Economic Segment)",
    "version": "18.0.1.1",
    "summary": "Adds parent accounts and hierarchical chart of accounts",
    "description": """ This module adds parent accounts and a hierarchical
    chart of accounts view.

    Features:
    - Adds a new account type 'view'
    - Adds parent account support
    - Displays chart of accounts hierarchy
    - Shows debit, credit, and balance on accounts
    - Allows filtering chart of accounts by date and target moves
    - Provides PDF and XLS reports
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "account",
    ],
    "data": [
        "security/account_parent_security.xml",
        "security/ir.model.access.csv",
        "views/account_view.xml",
        "views/coa_level_action.xml",
        "views/open_chart.xml",
        # "views/res_config_view.xml",
        "reports/account_parent_report_view.xml",
    ],
    "assets": {
        "web.assets_common": [
            "tbip_account_parent/static/src/scss/coa_hierarchy.scss",
        ],
        "web.assets_backend": [
            "tbip_account_parent/static/src/js/account_parent_backend.js",
            "tbip_account_parent/static/src/js/account_type_selection.js",
            "tbip_account_parent/static/src/xml/account_parent_backend.xml",
            "tbip_account_parent/static/src/xml/account_parent_line.xml",
        ],
    },
    "images": "tbip_account_parent/static/description/icon.png",
    "license": "OPL-1",
    "installable": True,
    "auto_install": False,
    "application": True,
    "post_init_hook": "_assign_account_parent",
}
