{
    "name": "ImpactPRO Procurement Plan Tier Validation",
    "summary": "Extends the functionality of Procurement to "
    "support a tier validation process.",
    "version": "18.0.1.14",
    'category': 'Accounting',
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_ifmis_procurement", "tbip_base_tier_validation","tbip_tier_validation_history","tbip_budget_distribution"],
    'images': "tbip_procurement_plan_tier_validation/static/description/icon.png",
    "data": [
        'views/procurement_plan_views.xml'        
        ],
}