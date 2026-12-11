{
    'name': 'ImpactPRO Approval History Report - Account Move',
    'version': '18.0.0.1',
    'summary': 'Account Move details in the Approval History Report.',
    'description': """
        Adds Journal Entries, Vendor Bills, Debit Notes, Vendor Credit Notes,
        Customer Invoices, Customer Credit Notes and Receipts to the
        Approval History Report.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_approval_history_report',
        'tbip_account_move_tier_validation',
    ],
    'data': [],
    'assets': {},
    'images': "tbip_approval_history_report_account_move/static/description/icon.png",
    'demo': [],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': True,
    'application': False,
}
