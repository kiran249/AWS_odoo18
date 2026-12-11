{
    'name': 'ImpactPRO Budget Funds',
    'version': '18.0.0.0.5',
    'summary': 'This module manages the customisations for the Budget Fund Module.',
    'description': '''This module manages the customisations for the Budget Fund Module.
Provides the Budget Fund document (receiving and giving line items) and
adds Budget Fund parameters (Maximum Budget Increase / Reduction
percentages and Transfer Rules) to the Chart of Accounts under a dedicated
Budget Fund Params tab.
    ''',
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['mail', 'tbip_fiscal_year',
                'tbip_account_move_tier_validation',
                'tbip_budget_control',
                'tbip_budget_planning_tier_validation',
                'tbip_budget_adjustment_t1_tier_validation',
                'tbip_budget_contingency',
                'tbip_budget_surrender_tier_validation',
                'tbip_budget_supplimentary_tier_validation'],
    'data': [
        'security/ir.model.access.csv',
        'views/account_account_views.xml',
        'views/budget_fund.xml',
        'views/budget_adjustment_t1_views.xml',
        'views/account_analytic_account_view.xml',
        'views/budget_planning_views.xml'
        
    ],
    'images': 'tbip_budget_funds/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
