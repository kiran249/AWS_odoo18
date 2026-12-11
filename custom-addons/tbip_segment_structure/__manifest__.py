{
    'name': 'ImpactPRO Segment Structure',
    'version': '18.0.0.0.2',
    'summary': 'Segment level structure for analytic plans with code split',
    'description': """
        * Segment Structure master: define levels (name, sequence, digits) per segment.
        * Analytic Plan: load the segment's level structure into the plan.
        * Analytic Account: split the code into levels, showing each level's code and name.
        * Dynamic Group By: every level name (e.g. Province, District) becomes a Group By option on analytic accounts.

    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['tbip_base'],

    'data': [
       'security/ir.model.access.csv',
       'views/account_analytic_plan_views.xml',
       'views/account_analytic_account_views.xml',
       'views/segment_structure_views.xml',
       'views/menu.xml'
    ],
    'assets': {
        'web.assets_backend': [],
    },
    'images': [
        'tbip_segment_structure/static/description/icon.png',
    ],

    'demo': [],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}