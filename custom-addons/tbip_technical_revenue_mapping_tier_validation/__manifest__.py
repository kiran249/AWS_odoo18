{
    "name": "ImpactPRO Technical Revenue Mapping Tier Validation",
    "version": "18.0.0.1",
    "summary": "Tier Validation for Technical Revenue Mapping",
    "description": """
        This module extends the Technical Revenue Mapping
        functionality to support tier-based validation workflows.

        Features:
        - Multi-level approval
        - Tier validation
        - Approval history
        - Forward / Return
        - Batch validation
        - Batch rejection
        - Technical Revenue Mapping approval workflow
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_bill_management",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": [
        "tbip_technical_revenue_mapping_tier_validation/static/description/icon.png",
    ],
    "data": [
        "views/organization_account_mapping_views.xml",
        "data/tier_definition_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_technical_revenue_mapping_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "application": False,
    "auto_install": False,
}