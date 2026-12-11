{
    'name': 'Fiscal Closing Checklist',
    'version': '18.0.0.3',
    'summary': 'Closing checklist and closing instructions for fiscal years and periods',
    "description": """ This module provides a feature for Check List in Fiscal Year.
    """,
    'category': 'Accounting',
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    'depends': ['account', 'analytic', 'mail', 'tbip_fiscal_year','tbip_revenue_receipt_tier_validation','tbip_revenue_bank_deposit_tier_validation','tbip_asset_acquisition_tier_validation','tbip_account_assets_tier_validation','tbip_dmfas_integration','tbip_payment_order_tier_validation','tbip_purchase_extension','tbip_account_bank_reconciliation_report',],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'report/fiscal_check_list_report.xml',
        'wizard/fiscal_year_close_wizard_views.xml',
        'views/fiscal_check_views.xml',
        'views/fiscal_year_views.xml',
        'views/fiscal_closing_instruction_views.xml',
        'views/menu.xml',
    ],
    'images': "tbip_fiscal_check_list/static/description/icon.png",
    'license': 'LGPL-3',
    "installable": True,
    "auto_install": False,
    "application": True,
    
}
