{
    "name": "ImpactPRO Payment Order Tier Validation",
    "version": "18.0.0.18",
    "summary": "Tier Validation for Payment Order",
    "description": """
        Payment Order Tier Validation

        This module extends the Payment Order functionality
        to support tier-based approval workflows. It enables
        multi-level approvals, review history, forward/return,
        and controlled validation of Payment Orders.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "tbip_payment_processing",
        "tbip_cash_management",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": [
        "tbip_payment_order_tier_validation/static/description/icon.png",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/tier_definition_data.xml",
        "data/ir_cron.xml",
        "wizards/payment_order_reject_wizard.xml",
        "views/payment_order_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_payment_order_tier_validation/static/src/js/tier_patch.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}