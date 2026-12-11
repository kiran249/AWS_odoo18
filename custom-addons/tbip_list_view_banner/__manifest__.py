# -*- coding: utf-8 -*-
{
    'name': 'ImpactPRO List View Banner',
    'version': '18.0.0.0.17',
    'summary': 'Dynamic configurable banners for any list view in Odoo',
    'description': """
        Configurable banners to any model's list view.
        Configure which models get banners, what shortcut buttons appear,
        and which models those buttons open — all from a single configuration screen.

       
    """,
    'category': 'Technical',
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'depends': ['web', 'base_setup','mail','tbip_fiscal_year','account'],
    'data': [
        'security/ir.model.access.csv',
        'views/list_view_banner_config_views.xml',
        'views/menu.xml',
    ],
     'assets': {
        'web.assets_backend': [
            'tbip_list_view_banner/static/src/css/banner.css',
            ('after', 'account/static/src/views/**/*',
             'tbip_list_view_banner/static/src/js/banner_controller.js'),
            ('after', 'account/static/src/views/**/*',
             'tbip_list_view_banner/static/src/xml/banner_template.xml'),
        ],
    },
    'images': "tbip_list_view_banner/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}