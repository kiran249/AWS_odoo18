{
    'name': "ImpactPRO Enhanced O2M Tables",
    'version': '18.0.0.0.4',
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'summary': "Spreadsheet-style toolbar (filters, bulk edit, Excel import/"
               "export, paste, duplicate, hierarchy) on every one2many list, "
               "custom widgets included, without any setup.",
    'description':
                """
                Adds a toolbar to every one2many field shown as a list in a form view:
                per-column filters, row selection and bulk edit, Excel/CSV import and
                export, paste from Excel, line duplication and hierarchy view.
                Works on custom x2many widgets too (core or your own): the toolbar is layered
                on top of the widget, which keeps its own behaviour and template.
                """,
    'depends': ['web'],
    'data': [
        'security/security.xml',
        'data/config_parameter.xml',
        ],
    'assets': {
        'web.assets_backend': [
            'tbip_web_o2m_enhanced/static/src/o2m_enhanced_field.js',
            'tbip_web_o2m_enhanced/static/src/o2m_enhanced_field.scss',
            'tbip_web_o2m_enhanced/static/src/auto_enhance.js',
            ('after',
             'web/static/src/views/list/list_renderer.xml',
             'tbip_web_o2m_enhanced/static/src/o2m_enhanced_field.xml'),
        ],
    },
    'images': "tbip_web_o2m_enhanced/static/description/icon.png",
    'installable': True,
    'license': 'LGPL-3',
}