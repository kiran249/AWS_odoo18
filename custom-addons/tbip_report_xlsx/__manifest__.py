{
    'name': 'ImpactPRO Base Report XLSX',
    'version': '18.0.0.0.1',
    'summary': 'Base module to create xlsx report',
    'description': """Base module to create xlsx report""",
    'category': 'Reporting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': ['base', 'web'],
    'data': [
        'demo/report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_report_xlsx/static/src/js/report/action_manager_report.esm.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
