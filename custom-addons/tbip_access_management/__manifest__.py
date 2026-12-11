# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO Access Management',
    'version': '18.0.0.7',
    'category': 'Technical',
    'summary': 'Advanced Access Management — Single Form, All Restriction Tabs',
    'description': """
        Comprehensive access management with a SINGLE rule form containing
        all restriction types as tabs:
        - Hide Menu (user + group based, company scoped)
        - Model Access:  UI flags (readonly, hide create/delete/duplicate/archive/export/import/chatter/reports per model)
        - Field Access (hide / readonly / required per field per model)
        - Domain Access (hard record-level domain filters)
        - Button / Tab Access (hide buttons and notebook pages)
        - Hide Reports (per-model report hiding from print/cog menu)
        - Hide Filter / Group By (search view)
        - Chatter (global + per-model hide)
        - Global flags: Read-Only User, Disable Developer Mode, Hide Import/Export/Archive/Duplicate
        - Navbar: current user's Access Role shown in the top bar (systray)
    """,
    'author': 'Techno Brain Group',
    'depends': ['base', 'web', 'mail'],
    'data': [
        'security/access_management_groups.xml',
        'security/ir.model.access.csv',
        'views/tbip_access_rule_views.xml',
        'views/res_users_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_access_management/static/src/js/debug.js',
            'tbip_access_management/static/src/js/chatter.js',
            'tbip_access_management/static/src/js/views/list_controller.js',
            'tbip_access_management/static/src/js/views/form_controller.js',
            'tbip_access_management/static/src/js/x2many.js',
            'tbip_access_management/static/src/js/form_cog_menu.js',
            'tbip_access_management/static/src/js/role_systray.js',
            'tbip_access_management/static/src/xml/role_systray.xml',
            'tbip_access_management/static/src/scss/role_systray.scss',
        ],
    },
    'images': "tbip_access_management/static/description/icon.png",
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
