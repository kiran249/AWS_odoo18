{
    'name': 'ImpactPRO Accounting Suite Base',
    'version': '18.0.0.4',
    'category': 'Accounting/Accounting',
    'summary': 'Shared reporting engine for the accounting suite',
    'description': 'The "ImpactPRO Accounting Suite Base" module is the shared engine used '
                   'by the other modules in this suite. It records every report render in '
                   'an append-only execution log with the user, timestamp, options '
                   'snapshot and caches results '
                   'against a per-company move-version counter so a cached payload is '
                   'reused only while the ledger is unchanged. It also provides a '
                   'multi-company, analytic-aware parameterised SQL builder, a '
                   'currency-aware XLSX writer and a three-tier User / Manager / read-only '
                   'Auditor privilege model.',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'account',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/paperformat.xml',
        'report/eh_report_base.xml',
        'report/account_move_report.xml',
        'views/report_execution_views.xml',
        'views/dynamic_report_views.xml',
        'views/report_wizard_views.xml',
        #'views/res_config_settings_views.xml',
        'data/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            ('prepend', 'tbip_account_base/static/src/scss/eh_tokens.scss'),
        ],
    },
    "images": "tbip_account_base/static/description/icon.png",
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
