{
    'name': 'ImpactPRO Cash Denomination',
    'version': '18.0.0.0.12',
    'author': 'Techno Brain Group',
    'website': 'technobraingroup.com',
    'license': 'LGPL-3',
    'category': 'Accounting/Payment',
    'summary': 'Denomination-wise cash inventory for payments and receipts',
    'description': """
Cash Denomination Management
============================
Tracks physical cash by denomination as storable product variants.
On confirmation of an account.payment, a wizard lets the cashier enter the
note count per denomination. Inbound payments increase denomination stock,
outbound payments decrease it, with total-match and availability validation.
Includes denomination transaction reporting (today / weekly / monthly / range).
""",
    'depends': [
        'stock',
        'account',
        'tbip_base',
        'tbip_inventory_base',
        'tbip_payment_processing',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/cash_denomination_data.xml',
        'data/cash_operation_types_data.xml',
        'wizard/cash_denomination_wizard_views.xml',
        'wizard/cash_denomination_report_wizard_views.xml',
        'views/product_views.xml',
        'views/stock_picking_views.xml',
        'views/cash_denomination_transaction_views.xml',
        'views/cash_denomination_report_views.xml',
        'views/account_payment_views.xml',
        'views/res_config_settings_views.xml',
        'views/stock_location.xml',
        'views/cash_currency_denomination_views.xml',
        'views/res_partner_views.xml',
        'views/menus.xml',
    ],
    'images': 'tbip_cash_denomination/static/description/icon.png',
    # NOTE: place the standard ImpactPRO logo at static/description/icon.png
    'application': False,
    'installable': True,
}
