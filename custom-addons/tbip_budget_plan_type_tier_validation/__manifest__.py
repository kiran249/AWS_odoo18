{
    "name": "ImpactPRO Budget Plan Type Tier Validation",
    "summary": "Extends the functionality of budget plan type to"
    "support a tier validation process.",
    "version": "18.0.0.1",
    "category": "Accounting",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_budget_plan", "tbip_base_tier_validation","tbip_tier_validation_history","tbip_base_tier_validation_forward"],
    'images': "tbip_budget_plan_type_tier_validation/static/description/icon.png",
    "data": [
        'views/budget_plan_type_views.xml',
        ],
     'assets': {
    'web.assets_backend': [
        'tbip_budget_plan_type_tier_validation/static/src/js/tier_patch.js',
    ],
},
}