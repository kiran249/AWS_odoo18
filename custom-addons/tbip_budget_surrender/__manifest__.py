{
    'name': 'ImpactPRO Budget Surrender',
    'version': '18.0.0.0.7',
    'summary': 'This module manages the customisations for the Budget Surrender Module.',
    'description': """This module manages the customisations for the Budget Surrender Module.
Adds the Budget Surrender menu under Budget, with the budget.surrender model and its
segmented surrender lines (budget.surrender.line).
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['tbip_base','tbip_budget_distribution','tbip_revision','tbip_fiscal_year', 'mail','tbip_budget_adjustments'],
    'data': [
        'security/ir.model.access.csv',
        'data/budget_surrender_sequence.xml',
        'views/account_journal_views.xml',
        'views/budget_surrender_views.xml',
        'views/account_account_views.xml',
    ],
    'images': 'tbip_budget_surrender/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
