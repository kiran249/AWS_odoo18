# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Statusbar Time Widget',
    'version': '18.0.0.2',
    'summary': 'Shows time spent in each state on the status bar widget',
    'description': """
        Adds a custom statusbar widget that displays, with each state label,
        the total time the record has spent in that state.
        Apply it via widget="statusbar_time" on any Many2one/selection state field.
    """,
    'category': 'Technical',
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'depends': ['web',],
    'data': [
        
        
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_statusbar_time_widget/static/src/css/statusbar_time.css',
            'tbip_statusbar_time_widget/static/src/xml/statusbar_time.xml',
            'tbip_statusbar_time_widget/static/src/js/statusbar_time_widget.js',
        ],
    },
    'images': "tbip_statusbar_time_widget/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
