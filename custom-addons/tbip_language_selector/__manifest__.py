# -*- coding: utf-8 -*-

{
    'name': 'ImpactPRO Language Selector',
    'version': '18.0.0.4',
    'category': 'Translator',
    'summary': 'Easily change the back-end language with a simple selector.',
    'description': """
        User can select, change, or add a language in the systray bar in the
        back-end, allowing the user to switch languages easily.
    """,
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['base'],
    'assets': {
        'web.assets_backend': [
            'tbip_language_selector/static/src/xml/**/*.xml',
            'tbip_language_selector/static/src/js/**/*.js',
            'tbip_language_selector/static/src/css/**/*.css',
        ],
    },
    'images': ['static/description/icon.png'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}