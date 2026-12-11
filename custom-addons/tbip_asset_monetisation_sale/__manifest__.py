{
    'name': 'ImpactPRO Asset Monetisation (Sale & Rental and lease)',
    'version': '18.0.0.1.2',
    'category': 'Accounting/Accounting',
    'summary': 'Sale and rental of government assets on sale.order (FIN.P02)',
    'description': '''
        Asset Monetisation (FIN.P02) built on Odoo's Sales engine.

        Extends sale.order with a monetisation type (Sale / Rental) and an
        asset link on the order line (to is_asset products / register
        assets). Reuses the full sale.order transaction engine (customer,
        lines, pricing, taxes, quotation to confirmation) instead of a
        bespoke model.

        On confirmation:
        - Sale: the linked asset is disposed (reusing the asset disposal
          engine).
        - Rental: the asset is marked as encumbered (rented) while remaining
          in the register and continuing to depreciate.

        A dedicated Monetisation menu (Sale / Rental / Lease) sits alongside the
        other asset processes. Invoicing and stock flows are intentionally
        not used; revenue is handled downstream (T09).
    ''',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'sale_management',
        'account',
        'tbip_account_assets',
        'tbip_base',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/monetise_wizard_views.xml',
        'data/rental_contract_data.xml',
        'data/sale_sequence_data.xml',
        'data/cron.xml',
        'views/sale_order_views.xml',
        'views/product_views.xml',
        'views/asset_views.xml',
        'views/rental_contract_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
        'data/menus.xml',
    ],
    'assets': {
    'web.assets_backend': [
        'tbip_asset_monetisation_sale/static/src/js/statusbar_label_patch.js',
    ],
},
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
