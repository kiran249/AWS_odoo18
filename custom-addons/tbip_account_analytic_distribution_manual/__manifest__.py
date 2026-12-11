# Copyright 2024 Tecnativa - Carlos Lopez
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "ImpactPRO Account Analytic Distribution Manual",
    "summary": "Account analytic distribution manual",
    "version": "18.0.0.1",
    "license": "AGPL-3",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "category": "Accounting",
    "depends": ["account"],
    "data": [
        "security/analytic_security.xml",
        "security/ir.model.access.csv",
        "views/account_analytic_distribution_manual_views.xml",
        "views/account_analytic_line_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_account_analytic_distribution_manual/static/src/components/**/*",
        ],
        "web.assets_tests": [
            "tbip_account_analytic_distribution_manual/static/src/tests/tours/**/*",
        ],
    },
    "images": "tbip_account_analytic_distribution_manual/static/description/icon.png",
    "installable": True,
}
