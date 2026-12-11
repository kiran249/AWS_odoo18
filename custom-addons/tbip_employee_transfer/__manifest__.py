{
    "name": "ImpactPRO Employee Transfer",
    "summary": "Manage employee transfers between organizations",
    "version": "18.0.0.1",
    "category": "Employees",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": [
        "hr",
        "tbip_base",
        "tbip_employee_enhancement",
        "tbip_employee_tier_validation"
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/employee_transfer_views.xml",
    ],
    'images': "tbip_employee_transfer_tier_validation/static/description/icon.png"
}