{
    "name": "ImpactPRO Employee Tier Validation",
    "summary": "Extends the functionality of employees to"
    "support a tier validation process.",
    "version": "18.0.0.8",
    "category": "Employees",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["hr","tbip_base", "tbip_base_tier_validation","tbip_tier_validation_history"],
    'images': "tbip_employee_tier_validation/static/description/icon.png",
    "data": [
        'views/hr_employee_views.xml',
        ],
}