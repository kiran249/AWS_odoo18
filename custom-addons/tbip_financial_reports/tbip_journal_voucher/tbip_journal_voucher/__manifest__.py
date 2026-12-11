
{
    "name": "ImpactPRO Journal Voucher",
    "summary": "This Module manages Journal Voucher Entries with required additional fields and options.",
    "version": "18.0.0.3",
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "description": """
        This Module manages Journal Voucher Entries with required additional fields and options.
    """,
    'images':[
    
    ],
    "license": "LGPL-3",
    "depends": ['account'],
    "data": [
        'security/ir.model.access.csv',
        'reports/voucher_report_template.xml',
        'reports/reports.xml',
        'wizards/account_match_wiz_view.xml',
        'views/debit_note_view.xml',
        'views/account_journal_views.xml',
        'views/account_move_views.xml',
        'views/account_account_views.xml',
            
    ],
    'images': "tbip_journal_voucher/static/description/icon.png",
    'installable': True,
    'auto_install': False,
    'application': True,
    
    

}
