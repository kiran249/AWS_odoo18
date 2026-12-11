# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    'name': 'ImpactPRO Spreadsheet - Record Spreadsheets',
    'version': '18.0.0.0.2',
    'category': 'Productivity',
    'summary': "Open spreadsheets from a smart button on any model's form view",
    'description': 'The "ImpactPRO Spreadsheet - Record Spreadsheets" module adds a '
                   'Spreadsheets smart button to the form view of any model enabled '
                   'in Settings > Spreadsheet, so users can create and open '
                   'spreadsheets linked to each document without any per-model view '
                   'XML. Each enabled model can have an optional template plus default '
                   'editor and reader groups, and linked spreadsheets show their '
                   'source document with a button back to it. The module also '
                   'includes fixes for the collapsed breadcrumbs dropdown and for '
                   'editors destroyed without leaving their collaborative session.',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_spreadsheet', 'base_setup',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/spreadsheet_record_config_views.xml',
        'views/spreadsheet_spreadsheet_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_spreadsheet_record/static/src/record_button/record_button.esm.js',
            'tbip_spreadsheet_record/static/src/record_button/record_button.xml',
        ],
        'spreadsheet.o_spreadsheet': [
            'tbip_spreadsheet_record/static/src/spreadsheet/legacy_dropdown_fix.xml',
            'tbip_spreadsheet_record/static/src/spreadsheet/renderer_session_fix.esm.js',
        ],
        'web.assets_tests': [
            'tbip_spreadsheet_record/static/tests/tours/record_spreadsheet_tour.esm.js',
        ],
    },
    "images": "tbip_spreadsheet_record/static/description/icon.png",
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}