{
    "name": "ImpactPRO Inter Government Tranfer",
    "version": "18.0.0.13",
    "summary": "Manages Inter-Government Transfer journal vouchers with dedicated transfer journals, segments, and validation options",
     "description": """
        Manages Inter-Government Transfer journal vouchers with dedicated transfer journals, segments, and validation options.
    """,
    
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": ['account','tbip_budget_distribution','tbip_journal_voucher','tbip_bill_processing','tbip_cash_management',],

    "data": [
        'security/ir.model.access.csv',
        "data/inter_government_transfer_sequence.xml",
        'views/account_account_views.xml',
        'views/account_move_views.xml',
        'wizard/inter_government_transfer_report_wizard_views.xml',
        'report/inter_government_transfer_report_templates.xml',
        'report/inter_government_transfer_report.xml',
       
    ],

    'images': "tbip_inter_government_transfer/static/description/icon.png",
    "license": "LGPL-3",
    'installable': True,
    'auto_install': False,
    'application': True,
    
}
