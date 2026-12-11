{
    'name': 'ImpactPRO Budget Allocation',
    'version': '18.0.0.0.22',
    'summary': 'This module manages the customisations for the Budget Allocation Module.',
    'description': """This module manages the customisations for the Budget Allocation Module.
Adds the Budget Allocation menu under Budget, with the budget.allocation model and its
segmented allocation lines (budget.allocation.line).
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['tbip_base', 'tbip_budget_control', 'tbip_budget_distribution', 'account', 'analytic', 'tbip_fiscal_year', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'data/budget_allocation_sequence.xml',
        'views/budget_allocation_views.xml',
        'views/consolidated_budget_allocation_views.xml',
    ],
    'images': 'tbip_budget_allocation/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
