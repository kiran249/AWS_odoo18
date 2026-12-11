{
    'name': 'ImpactPRO Custom Fonts',
    'version': '18.0.0.2',
    'category': 'Themes/Tools',
    'summary': 'Configure a custom font for the Odoo backend',
    'description': """
Custom Font Configurator
=========================
* Change the default font used across the Odoo backend (all apps) from a
  Settings picker - no SCSS edits, no asset rebuild, no restart.
* Manage a library of fonts: bundle your own TTF/WOFF/WOFF2 files with the
  module.
""",
    'author': 'Techno Brain Group',
    'website': 'https://technobraingroup.com',
    'license': 'LGPL-3',
    'depends': ['base_setup', 'web','tbip_base'],
    'data': [
        'security/ir.model.access.csv',
        'data/tbip_custom_font_data.xml',
        'views/tbip_custom_font_templates.xml',
        'views/tbip_custom_font_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'images': "tbip_custom_fonts/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
    'uninstall_hook': 'uninstall_hook',
}
