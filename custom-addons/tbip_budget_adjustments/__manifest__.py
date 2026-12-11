{
    'name': 'ImpactPRO Budget Adjustments',
    'version': '18.0.0.1.18',
    'summary': 'This module manages the customisations for the Budget Adjustments Module.',
    'description': '''This module manages the customisations for the Budget Adjustments Module.
Provides the Budget Adjustment document (receiving and giving line items) and
adds Budget Adjustment parameters (Maximum Budget Increase / Reduction
percentages and Transfer Rules) to the Chart of Accounts under a dedicated
Budget Adjustment Params tab.
    ''',
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['account', 'mail', 'tbip_fiscal_year', 'tbip_budget_distribution', 'tbip_revision', 'tbip_multi_level_headers'],
    'data': [
        'security/ir.model.access.csv',
        # 'security/security.xml',
        'data/budget_adjustment_sequence.xml',
        'data/budget_adjustment_t1_sequence.xml',
        'views/account_account_views.xml',
        'views/budget_adjustment_views.xml',
        'views/budget_distribution_t1_views.xml',
        'views/budget_adjustment_t1_request_views.xml',
        'views/budget_adjustment_t1_views.xml',
    ],
    'images': 'tbip_budget_adjustments/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
