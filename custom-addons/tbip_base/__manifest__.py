{
    'name': ' ImpactPRO Base',
    'version': '18.0.0.1.48',
    'sequence':'1',
    'summary': 'This module manages the customisations for the Accounting Module in the TBIP',
    'description': """ This module manages the customisations for the Accounting Module in the TBIP
    """,
    'category':'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['account','analytic','tbip_account_parent','contacts','tbip_web_theme','tbip_remove_login_links','tbip_disable_odoo_online','tbip_journal_sequence'],
    'data': [
            'data/demo_data.xml',
            'security/ir.model.access.csv',
            'security/security.xml',
            'views/res_config_settings_view.xml',
            'views/res_company.xml',

            'views/res_country_views.xml',
            'views/res_bank_views.xml',
            'views/account_account_views.xml',
            'views/account_chapter_views.xml',
            'views/account_analytic_account.xml',
            'views/analytic_account_line_views.xml',
            'views/account_analytic_plan_views.xml',
            'views/bill_type_views.xml',
            # 'views/beneficiary_type_views.xml',            
            'views/res_users.xml',
            'views/account_journal_views.xml',
            'views/account_move_views.xml',
            'views/account_payment_views.xml',
            'views/sub_status_views.xml',
            'views/res_partner_view.xml',
            'views/auth_document_view.xml',
            'views/ir_module_views.xml'

        ],
    'post_init_hook': 'post_init_hook',
    "assets":
        {
            "web.assets_backend": [
            'tbip_base/static/src/js/analytic_org_chart.js',
            'tbip_base/static/src/js/delete_confirm_dialogue.js',
            'tbip_base/static/src/xml/org_chart_template.xml',
            'tbip_base/static/src/scss/org_template_style.scss',
            'tbip_base/static/src/scss/menuitem_bold.scss',
            ],

            },
    'images': "tbip_base/static/description/icon.png",
    'test': [],
    'demo': [],
    'license': "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}




