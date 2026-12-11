{
    'name': 'ImpactPRO Budget Supplimentary',
    'version': '18.0.0.1.2',
    'summary': 'This module manages the customisations for the Budget Supplimentary',
    'description': """This module manages the customisations for the Budget Supplimentary.
    Adds the Budget Supplimentary menu under Budget, with the budget.supplimentary model.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['tbip_budget_adjustments','tbip_fiscal_year', 'mail','tbip_budget_adjustments','tbip_base'],
    'data': [
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'views/budget_supplimentary_views.xml',
        'views/budget_adjustment_t1_views.xml',
        'views/res_config.xml'
    ],
    'assets': {
    'web.assets_backend': [
       
        'tbip_budget_supplimentary/static/src/js/budget_supplimentary_patch.js',
    ],
},
    'images': 'tbip_budget_supplimentary/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
