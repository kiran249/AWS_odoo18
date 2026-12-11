{
    'name': 'ImpactPRO Budget Contingency',
    'version': '18.0.0.1.7',
    'summary': 'This module manages the customisations for the Budget Contingency Module.',
    'description': """This module manages the customisations for the Budget Contingency Module.
Adds the Budget Contingency menu under Budget, with the budget.contingency model and its
segmented contingency lines (budget.contingency.line).
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['account','tbip_base', 'tbip_budget_distribution','tbip_budget_control','tbip_budget_adjustments'],
    'data': [
        'security/ir.model.access.csv',
        'data/budget_contingency_sequence.xml',
        'views/budget_contingency_views.xml',
        'views/account_account_views.xml',
        'views/account_analytic_account_view.xml',
        'views/account_journal_view.xml',
    ],
    'images': 'tbip_budget_contingency/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
