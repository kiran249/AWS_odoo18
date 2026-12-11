
{
    "name": "ImpactPRO Purchase Tier Validation",
    "summary": "Extends the functionality of Purchase Orders to "
    "support a tier validation process.",
    "version": "18.0.1.0.9",
    "category": "Purchases",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["purchase","tbip_base","tbip_base_tier_validation","tbip_tier_validation_history", "tbip_purchase_extension"],
    'images': "tbip_purchase_tier_validation/static/description/icon.png",
    "data": [
        "views/purchase_order_view.xml"
        ],
}
