{
    'name': 'ImpactPRO  Projects',
    'version': '18.0.0.1.41',
    'summary': 'Project creation and registration within IFMIS.',
    'description': """
        Extends Odoo Projects with IFMIS-specific fields for capital project creation
        and registration. Covers new project creation and project creation from an
        existing contract, including classification, financial details, budget linkage,
        program linkage, geo-location, milestones, and document uploads.
    """,
    'category': 'Purchase',
    "author": "Techno Brain Group",
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'license': 'LGPL-3',
    # 'tbip_account_asset_management' dropped so the asset modules can be
    # reworked independently; the Asset Details fields, computes and view
    # block are commented out alongside it.
    'depends': ['tbip_base', 'tbip_fiscal_year', 'tbip_ifmis_procurement', 'tbip_budget_control', 'project', 'analytic', 'account', 'tbip_purchase_extension'],
    'assets': {
    'web.assets_backend': [
        'tbip_project/static/src/css/project_selector.css',
        'tbip_project/static/src/scss/project_amount_columns.scss',
        'tbip_project/static/src/css/project_financial_summary.css',
        'tbip_project/static/src/js/project_financial_summary.js',
        'tbip_project/static/src/xml/project_financial_summary.xml',
    ],
    },
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/project_sequence.xml',
        'data/project_master_data.xml',
        'data/sequence_data.xml',
        'views/account_analytic_account_views.xml',
        'views/project_view_action.xml',
        'views/project_category_views.xml',
        'views/project_nature_views.xml',
        'views/project_type_output_views.xml',
        'views/project_sub_type_views.xml',
        'views/project_size_views.xml',
        'views/project_master_views.xml',
        'views/project_views.xml',
        'views/procurement_project_selector_views.xml',
        'views/menu_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'pre_migrate_hook': '_pre_migrate_hook',               # runs before data on upgrade
    'post_init_hook': '_create_default_sub_statuses',      # runs after install
    'post_migrate_hook': '_create_default_sub_statuses_migrate',  # runs after upgrade
    'images': ['tbip_project/static/description/icon.png'],

    'application': True,
    'installable': True,
}
