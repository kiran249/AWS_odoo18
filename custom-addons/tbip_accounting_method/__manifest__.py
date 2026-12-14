{
    'name': 'ImpactPRO Accounting Method',
    'version': '18.0.0.0.24',
    'summary': 'Manage different accounting methods within IFMIS.',
    'description': """
        Customizations in IFMIS to manage different accounting methods such as Cash Basis, Accrual Basis, 
        Modified Cash Basis, and Modified Accrual Basis, including handling of related journal entries and tax computations.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'license': 'LGPL-3',
    'depends': ['tbip_base','hr_expense'],
    'data': [
        #'security/security.xml',
        # 'wizard/partner_ledger_wiz.xml',
        # 'views/res_config_settings_view.xml',
        'views/account_move.xml',
        # 'views/account_account_views.xml',
        'views/hr_expense_views.xml'
    ],
    'images': "tbip_accounting_method/static/description/icon.png",
    

    'application': True,
    'installable': True,
}
