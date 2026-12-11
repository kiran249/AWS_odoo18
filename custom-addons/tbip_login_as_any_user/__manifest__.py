{
    'name': 'ImpactPRO Login As Any User',
    'version': '18.0.1.0.3',
    'category': 'Extra Tools',
    'summary': 'Admin can log in as any user',
    'description': 'The "ImpactPRO Login As Any User" module allows administrators to '
                   'switch to any user account without the need for '
                   'passwords or other authentication.',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['web', 'tbip_base'],
    'data': [
        'security/ir.model.access.csv',
        'views/res_config_settings_views.xml',
        'wizards/user_selection_views.xml'
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_login_as_any_user/static/src/js/systray_button.js',
            'tbip_login_as_any_user/static/src/xml/systray_button_templates.xml',
        ]},
    'license': 'LGPL-3',
    'installable': True,
    'auto-install': False,
    'application': False,
}