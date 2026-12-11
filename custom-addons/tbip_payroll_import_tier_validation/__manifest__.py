# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO Payroll Import Tier Validation",
    "version": "18.0.0.2",
    "summary": "Tier Validation for Payroll Import",
    "description": """
        This module extends the Payroll Import functionality
        to support tier-based validation workflows.

        Features:
        - Multi-level approval
        - Tier validation
        - Approval history
        - Forward / Return
        - Batch validation
        - Batch rejection
        - Payroll Import approval workflow
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_payroll_import",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": [
        "tbip_payroll_import_tier_validation/static/description/icon.png",
    ],
    "data": [
        "views/payroll_import_views.xml",
        "data/tier_definition_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_payroll_import_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "application": False,
    "auto_install": False,
}