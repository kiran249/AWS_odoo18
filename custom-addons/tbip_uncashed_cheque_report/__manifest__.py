{
    'name': 'ImpactPRO Uncashed Cheque Report',
    'version': '18.0.0.0.1',
    'summary': 'Cheques issued but not yet cashed, with aging and stale flag',
    'category': 'Accounting/Reporting',
    "description": """
        This module extends the Cheque Management Module and presents a PDF Report for cheques issued but not yet cashed, with aging and stale flag.
    """,
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'AGPL-3',
    'depends': ['tbip_cheque_management'],
    'data': [
        'security/ir.model.access.csv',
        'report/uncashed_cheque_report_templates.xml',
        'wizard/uncashed_cheque_report_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_uncashed_cheque_report/static/src/report_view.js',
            'tbip_uncashed_cheque_report/static/src/report_view.xml',
            'tbip_uncashed_cheque_report/static/src/report_view.scss',
        ],
    },
    'images': "tbip_uncashed_cheque_report/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
}