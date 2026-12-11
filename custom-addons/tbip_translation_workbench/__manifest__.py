{
    'name': 'ImpactPRO Translation Workbench',
    'version': '18.0.0.3',
    'author': 'Techno Brain Group',
    'website': 'technobraingroup.com',
    'license': 'LGPL-3',
    'category': 'Tools',
    'summary': ' Screen for translators to edit module translations directly',
    'description': """
Translation Workbench
=====================
Under ImpactPRO Translations menu user to fill in translations for a selected module and
language directly in a frontend table, without modifying PO files. Covers field
labels, selection values, menu/action text, help, Python _() validation messages
and translatable record data.
This module is Access driven through translation group allowed on each user.
    """,
    'depends': ['base'],
    'data': [
        'security/translation_security.xml',
        'security/ir.model.access.csv',
        'views/translation_task_views.xml',
        'views/translation_line_views.xml',
        'wizard/load_strings_wizard_views.xml',
        'views/translation_menus.xml',
    ],
    'images': 'static/description/icon.png',
    'application': True,
    'installable': True,
}
