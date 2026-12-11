{
    'name': 'ImpactPRO Cheque Management',
    'version': '18.0.0.0.16',
    "summary": "Maintenance of Stock of Cheque, built on native Odoo Inventory",
    'description': """
            ImpactPRO Cheque Management
            ============================

            This module provides comprehensive management of cheque stock using Odoo's
            native Purchase and Inventory functionalities.

            Key Features:
            -------------
            - Procure cheque books from banks through Odoo Purchase.
            - Maintain cheque books and individual cheque leaves as inventory.
            - Track the quantity and availability of cheque stock.
            - Maintain the lifecycle and state of individual cheque leaves.
            - Issue cheque books or cheque leaves to Treasuries for payment processing.
            - Track the utilization of cheque leaves during payment transactions.
            - Automatically update cheque leaf status and cheque stock quantities upon
            issuance and payment.
            - Provide visibility into the availability, issuance, and utilization of
            cheque stock.

            The module ensures end-to-end traceability of cheques from their acquisition
            from banks through inventory management, issuance to Treasuries, and eventual
            utilization for payments.
            """,
    'author': 'Techno Brain Group',
    'website': 'technobraingroup.com',
    'license': 'LGPL-3',
    'category': 'Accounting',
    'depends': ['account', 'mail', 'stock', 'purchase', 'tbip_base', 'tbip_payment_processing', 'tbip_inventory_base', 'tbip_payment_allocation', 'tbip_account_assets', 'tbip_stock_interwarehouse_transfer'],
    'data': [
        'security/ir.model.access.csv',
	    'data/cheque_management_data.xml',
        'data/sequence.xml',
        'data/mail_template_data.xml',
        'data/cheque_cron_data.xml',
        'wizard/cheque_details_wizard.xml',
        'views/cheque_book_views.xml',
        'views/cheque_management_views.xml',
        'views/product_views.xml',
        'views/purchase_order_views.xml',
        'views/account_payment_views.xml',
        'views/res_config_settings_views.xml',
        'views/stock_picking_view.xml',
        "views/stock_interwarehouse_transfer_line_views.xml",
        'views/menu_views.xml',
        'views/payment_order_line_views.xml',

    ],
    'images': 'static/description/icon.png',
    'application': True,
    'installable': True,
}
