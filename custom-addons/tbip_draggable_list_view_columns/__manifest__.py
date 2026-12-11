{
    'name': 'ImpactPRO Draggable List View Columns',
    'summary': 'Drag and drop list view columns to reorder them',
    'description': """
Draggable List View Columns
=====================================

Drag list view column headers to reorder them. Column order is saved
per user in the browser and restored on next visit.

Use the "Refresh" item in the cog menu to reset columns to default.
""",
    'version': '18.0.0.1',
    'category': 'Tools',
    'license': 'LGPL-3',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['web'],
    'assets': {
        'web.assets_backend': [
            'tbip_draggable_list_view_columns/static/src/js/draggable_list_renderer.js',
            'tbip_draggable_list_view_columns/static/src/scss/draggable_list.scss',
            'tbip_draggable_list_view_columns/static/src/js/refresh_button.js',
            'tbip_draggable_list_view_columns/static/src/xml/refresh_button.xml',
        ],
    },
    'images': 'static/description/icon.png',
    'application': True,
    'installable': True,
    'auto_install': False,
}
