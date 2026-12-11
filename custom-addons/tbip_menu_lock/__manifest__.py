# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Menu Lock',
    'version': '18.0.0.1',
    'summary': """This Module will help to lock all the menu items""",
    'description': """User can choose the menus and set the password for lock 
    them""",
    'category': 'Extra Tools',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['web', 'contacts'],
    'data': [
            'security/ir.model.access.csv',
            'views/res_users_views.xml',
        ],
    'assets': {
        'web.assets_backend': [
            'tbip_menu_lock/static/src/js/lock_action.js',
            'tbip_menu_lock/static/src/xml/menu_lock.xml',
            'tbip_menu_lock/static/src/xml/navbar.xml',
            'tbip_menu_lock/static/src/css/menu_lock.css',
        ],
    },
    'license': 'AGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
