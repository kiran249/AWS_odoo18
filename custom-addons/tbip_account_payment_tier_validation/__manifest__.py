{
    'name': 'ImpactPRO Payment Tier Validation',
    'summary': 'Extends the functionality of Payment to support a tier validation process.',
    'description': """
ImpactPRO Payment Tier Validation
=================================
Extends the functionality of Payment to support a tier validation process.
""",
    'version': '18.0.0.10',
    'category': 'Accounts',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'LGPL-3',
    'application': False,
    'installable': True,
    'depends': ['account', 'tbip_base_tier_validation', 'tbip_tier_validation_history',],
    'images': 'tbip_account_payment_tier_validation/static/description/icon.png',
    'data': ['security/ir.model.access.csv',
             'views/account_payment_view.xml',
             'wizard/payment_reject_wizard_view.xml'],
}
