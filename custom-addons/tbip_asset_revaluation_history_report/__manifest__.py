{
    'name': 'ImpactPRO Asset Revaluation History Report',
    'version': '18.0.0.0.1',
    'summary': 'History of asset revaluations: prior and new value, change, approval',
    'category': 'Accounting/Reporting',
    "description": """
        This module extends the Cheque Management Module and presents a PDF Report for the history of asset revaluations: prior and new value, change, approval.
    """,
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'AGPL-3',
    'depends': ['tbip_account_asset_revaluation', 'web', 'tbip_account_assets'],
    'data': [
        'security/ir.model.access.csv',
        'views/asset_revalue_views.xml',
        'report/revaluation_history_report_templates.xml',
        'wizard/revaluation_history_report_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_asset_revaluation_history_report/static/src/report_view.js',
            'tbip_asset_revaluation_history_report/static/src/report_view.xml',
            'tbip_asset_revaluation_history_report/static/src/report_view.scss',
        ],
    },
    'images': "tbip_asset_revaluation_history_report/static/description/icon.png",
    'installable': True,
    'application': False,
    'auto_install': False,
}