{
    'name': 'ImpactPRO Cheque Book Usage Report',
    'version': '18.0.0.0.1',
    'summary': 'Cheque books and leaves by bank, cheque type and booklet type',
    "description": """
        This module extends the Cheque Management Module and presents a PDF Report for cheque books and leaves by bank, cheque type and booklet type.
    """,
    'category': 'Accounting/Reporting',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'AGPL-3',
    'depends': ['tbip_cheque_management'],
    'data': [
        'security/ir.model.access.csv',
        'report/cheque_usage_report_templates.xml',
        'wizard/cheque_usage_report_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_cheque_usage_report/static/src/report_view.js',
            'tbip_cheque_usage_report/static/src/report_view.xml',
            'tbip_cheque_usage_report/static/src/report_view.scss',
        ],
    },
    'images': "tbip_cheque_usage_report/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
}