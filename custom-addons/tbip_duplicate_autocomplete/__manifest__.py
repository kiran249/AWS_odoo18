{
    'name': 'ImpactPRO Duplicate Autocomplete',
    'version': '18.0.0.2',
    'summary': 'Generic autocomplete widget that suggests existing records while typing',
    'description': """
Provides a reusable OWL field widget - ``duplicate_name_autocomplete`` -
that renders any Char field with an autocomplete dropdown of existing
records matching what the user is typing. Meant to help prevent creation
of duplicate records (partners, employees, products, analytic accounts,
etc.).

This module ships infrastructure only. It does NOT modify any view.
Consumers apply the widget declaratively on the fields they choose:

    <field name="name"
           widget="duplicate_name_autocomplete"
           "/>

    """,
    'category': 'Extra Tools',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'LGPL-3',
    'depends': [
        'web','base'
    ],
    'data': [
        'views/res_partner_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_duplicate_autocomplete/static/src/**/*',
        ],
    },
    'images': 'tbip_duplicate_autocomplete/static/description/icon.png',

    'installable': True,
    'application': False,
    'auto_install': False,
}
