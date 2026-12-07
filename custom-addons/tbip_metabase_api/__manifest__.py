{
    'name': 'Metabase Dashboard (API)',
    'version': '18.0.1.0.1',
    'category': 'Productivity',
    'summary': 'Embed Metabase dashboards in Odoo using API Key authentication',
    'description': """
        Securely embed Metabase dashboards using API Key + Session Token authentication.
        Auto-discover dashboards from Metabase via API.
        Manually add dashboards by Metabase Dashboard ID.
        Group-based access control per dashboard.
        Configure Metabase connection in Odoo Settings.
        Supports both Signed JWT embedding and API session-based proxy.
    """,
    'author': 'ImpactPRO',
    'depends': ['base'],
    'external_dependencies': {
        'python': ['jwt', 'requests'],
    },
    'data': [
        'security/ir.model.access.csv',
        'views/res_config_settings_views.xml',
        'views/dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_metabase_api/static/src/js/dashboard.js',
            'tbip_metabase_api/static/src/xml/dashboard.xml',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
