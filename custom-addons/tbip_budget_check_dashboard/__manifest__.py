# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Budget Check Dashboard',
    'version': '18.0.0.0.4',
    'summary': 'Check distributed, allocated, committed and available budget for an accounting combination.',
    'description': """ Pick a fiscal year, a budget code and the segments of an
    accounting combination to see the approved T1 distribution, the budget
    allocated to an approved budget, and the practical spend, commitments,
    obligations, savings and balance against it.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': [
        'web',
        'account',
        'tbip_base',
        'tbip_fiscal_year',
        'tbip_budget_control',
        'tbip_budget_distribution',
        'tbip_ifmis_procurement',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dashboard_action.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_budget_check_dashboard/static/src/xml/budget_check_dashboard.xml',
            'tbip_budget_check_dashboard/static/src/scss/budget_check_dashboard.scss',
            'tbip_budget_check_dashboard/static/src/js/budget_check_dashboard.js',
        ],
    },
    'images': "tbip_budget_check_dashboard/static/description/icon.png",
    "license": "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': False,
}
