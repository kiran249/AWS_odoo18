# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Treasury Cash Planning',
    'version': '18.0.0.2',
    'summary': 'Integrated view of revenue and expenditure cash plans to assess overall cash availability and requirements.',
    'description': """ Treasury Cash Planning dashboard: approved revenue and expenditure
    cash plans side by side, organisation by organisation, by quarter and month,
    drilling down from ministries and provinces to the organisations beneath them;
    and the opening and expected closing cash of the period chosen.
    Read on demand, nothing is stored.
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
        'tbip_cash_management',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/dashboard_action.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_cash_plan_dashboard/static/src/scss/cash_plan_dashboard.scss',
            'tbip_cash_plan_dashboard/static/src/xml/cash_plan_dashboard.xml',
            'tbip_cash_plan_dashboard/static/src/js/cash_plan_dashboard.js',
        ],
    },
    'images': ['static/description/icon.png'],
    "license": "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}
