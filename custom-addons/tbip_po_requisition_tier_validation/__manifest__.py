{
    "name": "ImpactPRO PO Requisition Tier Validation",
    "summary": "Extends the functionality of PO Requisition to "
    "support a tier validation process.",
    "version": "18.0.0.4",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_ifmis_procurement", "tbip_base_tier_validation","tbip_tier_validation_history"],
    'images': "tbip_procurement_plan_tier_validation/static/description/icon.png",
    "data": [
        'views/po_requisition_views.xml'
        
        ],
}