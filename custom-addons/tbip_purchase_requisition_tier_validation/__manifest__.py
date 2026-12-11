{
    "name": "ImpactPRO Purchase Requisition Tier Validation",
    "summary": "Extends the functionality of Purchase Requisition to "
    "support a tier validation process.",
    "version": "18.0.0.2",
    'category': 'Accounting',
    'author': ' Techno Brain Global',
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_ifmis_procurement", "tbip_base_tier_validation","tbip_tier_validation_history"],
    'images': "tbip_purchase_requisition_tier_validation/static/description/icon.png",
    "data": [
        'views/purchase_requisition_views.xml'
        
        ],
}