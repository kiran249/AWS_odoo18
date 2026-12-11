{
    'name': 'ImpactPRO Login Page Style',
    'version': '18.0.0.4',
    'category': 'Themes/Backend',
    'summary': 'ImpactPRO  The Login Page With Different Styles',
    'description': 'The Module helps to customize login page with different '
                   'styles',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    "module_type": "official",
    'depends': ['auth_totp', 'tbip_remove_login_links'],
    'data': [
        'views/res_config_settings_view.xml',
        'views/login_template.xml',
    ],
    'assets': {
        'web.assets_frontend_minimal': [
            'tbip_web_login_styles/static/src/scss/style.scss',
        ],


    },
    'images': "tbip_web_login_styles/static/description/icon.png",
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
