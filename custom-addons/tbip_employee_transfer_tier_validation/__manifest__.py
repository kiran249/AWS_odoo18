{
    "name": "ImpactPRO Employee Transfer Tier Validation",
    "summary": "Extends the functionality of employee transfer to"
    "support a tier validation process.",
    "version": "18.0.0.2",
    "category": "Employees",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["hr","tbip_base", "tbip_base_tier_validation","tbip_tier_validation_history", "tbip_employee_transfer"],
    'images': "tbip_employee_transfer_tier_validation/static/description/icon.png",
    "data": [
        'views/employee_transfer_views.xml',
        ],
}