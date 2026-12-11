# Copyright 2022 CreuBlanca
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    'name': 'ImpactPRO Spreadsheet',
    'version': '18.0.0.0.3',
    'category': 'Productivity',
    'summary': 'Allow to create and edit spreadsheets',
    'description': 'The "ImpactPRO Spreadsheet" module adds the ability to create '
                   'and edit spreadsheets directly inside Odoo Community Edition, as '
                   'an alternative to the proprietary spreadsheet_edition module of '
                   'Odoo Enterprise. Users can create spreadsheets, import existing '
                   'files, insert pivot tables, lists and graphs from Odoo views, '
                   'define global filters, organise spreadsheets with tags, and edit '
                   'them collaboratively in real time. Access is controlled through '
                   'dedicated Spreadsheet User and Spreadsheet Manager groups.',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'spreadsheet', 'base_sparse_field', 'bus',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/spreadsheet_spreadsheet.xml',
        'data/spreadsheet_spreadsheet_import_mode.xml',
        'wizards/spreadsheet_select_row_number.xml',
        'wizards/spreadsheet_spreadsheet_import.xml',
    ],
    'demo': [
        'demo/spreadsheet_spreadsheet.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_spreadsheet/static/src/spreadsheet_tree/spreadsheet_tree_view.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet_tree/spreadsheet_tree_view.xml',
            'tbip_spreadsheet/static/src/spreadsheet/spreadsheet.scss',
            'tbip_spreadsheet/static/src/spreadsheet/spreadsheet_action.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/list_controller.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/list_renderer.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/list_controller.xml',
        ],
        'web.assets_backend_lazy': [
            'tbip_spreadsheet/static/src/spreadsheet/pivot_controller.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/graph_controller.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/pivot_controller.xml',
            'tbip_spreadsheet/static/src/spreadsheet/graph_controller.xml',
        ],
        'spreadsheet.o_spreadsheet': [
            'tbip_spreadsheet/static/src/spreadsheet/bundle/spreadsheet.xml',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/image_file_store.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/filter.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/filter_panel_datasources.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/spreadsheet_renderer.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/spreadsheet_controlpanel.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/spreadsheet_action.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/odoo_panels.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/chart_panels.esm.js',
            'tbip_spreadsheet/static/src/spreadsheet/bundle/chart_panel.esm.js',
        ],
    },
    "images": "tbip_spreadsheet/static/description/icon.png",
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}