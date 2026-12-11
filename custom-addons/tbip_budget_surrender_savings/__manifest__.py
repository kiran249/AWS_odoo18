{
    'name': 'ImpactPRO Budget Surrender Savings',
    'version': '18.0.0.0.5',
    'summary': 'This module manages the customisations for the Budget Surrender Savings Module.',
    'description': """This module manages the customisations for the Budget Surrender Savings Module.
Adds the Surrender Savings menu under Distribution, with the budget.surrender.savings
model and its segmented surrender.savings.line lines for capturing proposed and
acceptable savings against allocated budget.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_base',
        'tbip_budget_control',
        'tbip_budget_distribution',
        'tbip_budget_allocation',
        'tbip_budget_allocation_tier_validation',
        'account',
        'analytic',
        'tbip_fiscal_year',
        'mail',
        'tbip_budget_adjustments'
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/budget_surrender_savings_sequence.xml',
        'views/budget_surrender_savings_views.xml',
        'views/budget_budget_view_inherit.xml',
    ],
    'images': 'tbip_budget_surrender_savings/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
