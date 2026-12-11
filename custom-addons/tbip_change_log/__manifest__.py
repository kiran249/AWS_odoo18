# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Change Log',
    'version': '18.0.0.2',
    'category': 'Technical',
    'summary': "View module changes in Apps → Module Info → Change Log",
    'description': """

View module's change history directly from the Apps menu.

Open Apps → Module Info → Change Log to see what's new in each module.
""",
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",

    'depends': ['base'],
    'data': [
        'views/ir_module_module_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_change_log/static/src/css/tbip_changelog.css',
        ],
    },
    "images": "tbip_change_log/static/description/icon.png",

    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': True,
}
