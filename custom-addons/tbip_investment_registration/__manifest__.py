{
    "name": "ImpactPRO Investment Registration",
    "version": "18.0.0.9",
    "summary": "Investment Registration Management",
    "description": """
        This module allows users to register and manage investments,
        including investment details, agencies, amounts, duration,
        redemption dates and related documents.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",

    "depends": [
        "account",
        "base",
        "analytic",
        "tbip_base",
    ],

    "data": [
        "security/ir.model.access.csv",
        "data/investment_registration_sequence.xml",
        'data/investment_reminder_cron.xml',
        "views/res_partner_views.xml",
        'views/investment_type_views.xml',
        "views/investment_registration_views.xml",
        "views/psu_government_agency_views.xml",
        'wizard/investment_report_wizard_views.xml',
        'report/investment_report_templates.xml',
        'report/investment_report.xml',
        
    ],
    'images': "tbip_investment_registration/static/description/icon.png",
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}