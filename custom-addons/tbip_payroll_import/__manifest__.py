{
    "name": "ImpactPRO Payroll Operation",
    "version": "18.0.0.14",
    "summary": "Allocation of payroll and salary bill.",
    "description": """ This module allows allocation of payroll ans salary bill.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "account",
        "analytic",
        "tbip_base",
        "tbip_bill_management",
        "tbip_journal_voucher",
        
    ],
    'images': "tbip_payroll_import/static/description/icon.png",
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/sequence.xml',
        "data/product_data.xml",
        "data/contact_data.xml",
        'wizard/payroll_import_wizard_view.xml',
        'wizard/payroll_export_account_wizard_views.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
        'views/product_template_views.xml',
        'views/account_move_views.xml',
        'views/payroll_import_views.xml',
        'views/mass_sso_collection_views.xml'
        
    ],
    'assets': {
    'web.assets_backend': [
        'tbip_payroll_import/static/src/components/payroll_components/payroll_components.js',
        'tbip_payroll_import/static/src/components/payroll_components/payroll_components.xml',
    ],
    },
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}