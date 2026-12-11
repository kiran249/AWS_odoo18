{
    'name': 'ImpactPRO Flexible Chatter',
    'version': '18.0.0.1',
    'summary': 'Resizable and collapsible chatter panel',
    'description': 'Resize the chatter panel by dragging — collapse, expand, and save your preferred width',
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'category': 'Discuss',
    'depends': ['mail', 'web'],
    'data': [],
    'images': "tbip_flexible_chatter/static/description/icon.png",
    'assets': {
        'web.assets_backend': [
            'tbip_flexible_chatter/static/src/css/flexible_chatter.css',
            ('append', 'tbip_flexible_chatter/static/src/js/flexible_chatter.js'),
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',

}
