{
    "name": "ImpactPRO Strategic Expenditure Ceiling Tier Validation",
    "summary": "Extends the functionality of Strategic Expenditure Ceiling to "
    "support a tier validation process.",
    "version": "18.0.0.4",
    "category": "Accounting",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": [
        "tbip_budget_control",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
        "tbip_base_tier_validation_forward",
    ],
    "images": "tbip_budget_strategic_expenditure_tier_validation/static/description/icon.png",
    "data": [
        "views/strategic_expenditure_ceiling_views.xml",
        "data/tier_definition_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "tbip_budget_strategic_expenditure_tier_validation/static/src/js/tier_patch.js",
        ],
    },
}
