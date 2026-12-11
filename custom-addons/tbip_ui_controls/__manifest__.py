{
    'name': 'ImpactPRO UI Controls',
    'version': '18.0.1.0.4',
    'category': 'Extra Tools',
    'summary': 'This Module will help to customize mandatory fields and one2Many fields in odoo',
    'description': """User can customize the mandatory field's and one2Many fields view by
    different colors and custom symbol notation""",
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['contacts', 'web','tbip_base'],
    'data': [
        'views/res_config_settings_views.xml',
        ],
    'assets': {
        'web.assets_backend': [
            'tbip_ui_controls/static/src/**/*',
        ],
    },
    'images': ['static/description/icon.jpg'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
