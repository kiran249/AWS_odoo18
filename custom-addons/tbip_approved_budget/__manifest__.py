{
    'name': 'ImpactPRO Approved Budget',
    'version': '18.0.0.0.5',
    'summary': 'This module manages the Approved Budget.',
    'description': """This module manages the Approved Budget.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['account','analytic','tbip_budget_distribution'],
    'data': [
        'security/ir.model.access.csv',
        'views/approved_budget_views.xml',
        'views/account_analytic_line.xml',
        'views/analytic_plan_view.xml'
    ],
    
    'images': 'tbip_approved_budget/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
