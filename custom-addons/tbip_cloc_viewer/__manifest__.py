{
    'name': 'ImpactPRO CLOC Viewer',
    'version': '18.0.0.1',
    'category': 'Technical',
    'summary': "View CLOC (Count Lines of Code) for a module from the Apps form",
    'description': """
Expose system's built-in CLOC tool in the Apps module form view.
Adds a 'Count Lines of Code' button to the module header that opens a wizard
and show the number of code lines.
    """,
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'AGPL-3',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'wizards/module_cloc_report_views.xml',
        'views/ir_module_module_views.xml',
    ],
    "images": "tbip_cloc_viewer/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
}
