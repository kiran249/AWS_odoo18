{
    'name': ' ImpactPRO Advance Bill',
    'version': '18.0.0.35',
    'summary': 'This module manages the advance bill for the contrcat and non contrcat bill.',
    'description': """ This module manages the advance bill for the contrcat and non contrcat bill.
    """,
    'category':'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    'depends': ['account','tbip_base','tbip_fiscal_year','tbip_account_parent','tbip_budget_distribution','tbip_purchase_extension','tbip_journal_voucher', 'tbip_vendor_management'],
    'data': [
            "security/ir.model.access.csv",
            'views/advance_category_views.xml',
            'views/purchase_order.xml',
            'views/res_config_settings_views.xml',
            'views/bill_claim_type_views.xml',

            'views/account_move_view.xml',
            'views/account_payment_view.xml',
            
            'views/res_partner_views.xml',
            'views/product_template_view.xml',

        ],
    'assets': {
    
    },

    'images': "tbip_advance_bill_creation/static/description/icon.png",
    'test': [],
    'demo': [],
    'license': "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
}





