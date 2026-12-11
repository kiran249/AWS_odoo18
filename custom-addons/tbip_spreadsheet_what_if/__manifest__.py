# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    'name': 'ImpactPRO Spreadsheet - What-If Analysis',
    'version': '18.0.0.0.1',
    'category': 'Productivity',
    'summary': 'Goal Seek, Scenario Manager and Data Tables for spreadsheets',
    'description': 'The "ImpactPRO Spreadsheet - What-If Analysis" module adds '
                   'Excel-style What-If Analysis to ImpactPRO spreadsheets under '
                   'Data > What-If Analysis. Goal Seek finds the input value that makes '
                   'a formula reach a target value; Scenario Manager saves named sets '
                   'of input values, shows them and generates a Scenario Summary sheet '
                   'comparing result cells across scenarios; Data Table builds one- or '
                   'two-variable sensitivity tables using the same layout as Excel. '
                   'Everything runs in the browser on the o-spreadsheet engine, with no '
                   'Python or system dependencies and no external services.',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_spreadsheet',
    ],
    'assets': {
        'spreadsheet.o_spreadsheet': [
            'tbip_spreadsheet_what_if/static/src/what_if/sandbox.esm.js',
            'tbip_spreadsheet_what_if/static/src/what_if/plugins.esm.js',
            'tbip_spreadsheet_what_if/static/src/what_if/panels.esm.js',
            'tbip_spreadsheet_what_if/static/src/what_if/panels.xml',
        ],
        'web.assets_backend': [
            'tbip_spreadsheet_what_if/static/src/what_if/what_if.scss',
        ],
    },
    "images": "tbip_spreadsheet_what_if/static/description/icon.png",
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}