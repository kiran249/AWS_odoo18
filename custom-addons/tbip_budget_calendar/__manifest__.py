{
    'name': ' ImpactPRO Budget Calendar',
    'version': '18.0.1.9',
    'summary': 'This module manages the customisations for the Budget Calendar.',
    'description': """ This module manages the customisations for the Budget Calendar.
    """,
    'category':'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['account', 'tbip_budget_control','tbip_statusbar_time_widget', 'tbip_calendar_public_holiday', 'resource'],
    'data': [
            'security/ir.model.access.csv',
            'data/sequence.xml',           
            'views/budget_calendar_views.xml',
            'views/budget_circular_view.xml',
            "views/res_company_views.xml",
            'data/ir_cron_data.xml',
        ],
    'images': "tbip_budget_calendar/static/description/icon.png",
    'test': [],
    'demo': [],
    'license': "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}





