{
    'name': 'ImpactPRO Revenue Recording',
    'version': '18.0.0.19',
    'summary': 'Recording, Review and Accounting of Government Revenue Receipts.',
    'description': """
    This module manages the recording and accounting of government revenue
    receipts.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',

    'depends': [
        'account',
        'mail',
        'tbip_base',
        'tbip_account_payment_mode',
        'tbip_budget_distribution',
        'tbip_journal_voucher',
    ],

    'data': [
        'security/ir.model.access.csv',
        'security/groups.xml',
        'data/sequence.xml',
        'data/cron.xml',
        'reports/report.xml',
        'reports/revenue_receipt_template.xml',
        'reports/daily_collection_report_preview.xml',
        'reports/daily_collection_report_templates.xml',
        'reports/revenue_bank_deposit_report.xml',
        'wizard/revenue_receipt_import_wizard_views.xml',
        'wizard/daily_collection_report_wizard.xml',
        'wizard/revenue_bank_deposit_payment_wizard_views.xml',
        'wizard/revenue_bank_deposit_report_wizard_views.xml',
        'wizard/revenue_cheque_status_wizard_views.xml',
        'views/revenue_type_views.xml',
        'views/account_journal_views.xml',
        'views/res_partner_views.xml',
        'views/account_analytic_account_views.xml',
        'views/account_account_views.xml',
        "views/account_payment_mode_views.xml",
        'views/account_payment_views.xml',
        'views/revenue_receipt_views.xml',
        'views/revenue_bank_deposit_views.xml',
        'views/menu.xml',
    ],

    'assets': {
        'web.assets_backend': [
            "tbip_revenue_recording/static/src/js/form_save_button.js",
            "tbip_revenue_recording/static/src/xml/form_save_button.xml",
        ],
    },

    'images': [
        'tbip_revenue_recording/static/description/icon.png',
    ],

    'demo': [],

    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}