{
    'name': 'ImpactPRO Deposit Tracking',
    'version': '18.0.0.8',
    'summary': 'Recording and Tracking of Non-Revenue Deposits/Receipts.',
    'description': """
        This module manages the recording and tracking of non-revenue
        deposits/receipts, including deposit creation, approval,
        accounting, maturity tracking, refunds, and conversion to
        government revenue.
    """,
    'category': 'Accounting',
    'author': 'Techno Brain Group',
    'company': 'Techno Brain Shared Services Private Limited',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'account',
        'mail',
        'tbip_base',
        'tbip_bill_management',
        'tbip_journal_voucher',
        
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/demo_data.xml',
        'data/sequence.xml',
        'data/ir_cron.xml',
        'wizard/public_deposit_convert_wizard_views.xml',
        'wizard/public_deposit_refund_wizard_views.xml',
        'views/public_deposit_type_views.xml',
        'views/account_journal_views.xml',
        'views/res_partner_views.xml',
        'views/public_deposit_views.xml',
        'views/menu.xml'
        
    ],
    'assets': {
        'web.assets_backend': [
        ],
    },
    'images': 'tbip_deposit_tracking/static/description/icon.png',
    'demo': [],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}