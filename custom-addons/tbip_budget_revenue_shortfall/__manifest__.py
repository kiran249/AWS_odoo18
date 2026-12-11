{
    'name': 'ImpactPRO Budget Revenue Shortfall',
    'version': '18.0.0.1.1',
    'summary': 'Captures projected revenue short-fall against the approved budget.',
    'description': """
ImpactPRO Budget Revenue Shortfall
==================================
Step 1 of the Supplementary Budget Document (SBD): captures the projected
revenue short-fall against the approved budget and computes the revised
revenue budget per revenue head.
""",
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_base',
        'tbip_budget_distribution',
        'tbip_budget_adjustments',
        'mail',
    ],
    'images': "tbip_budget_revenue_shortfall/static/description/icon.png",
    'data': [
        'security/ir.model.access.csv',
        'views/budget_revenue_shortfall_views.xml',
        'views/res_config.xml'

    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_revenue_shortfall/static/src/js/revenue_shortfall_patch.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
