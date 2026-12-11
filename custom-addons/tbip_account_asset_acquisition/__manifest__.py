{
    'name': 'ImpactPRO Asset Acquisition',
    'version': '18.0.1.3',
    'category': 'Accounting/Accounting',
    'summary': 'Asset acquisition request and register creation (incl. project & receipt auto-registry)',
    'description': '''
        Asset Acquisition process for ImpactPRO IFMIS.

        Captures asset acquisition requests from manual entry and, on
        approval, mints a permanent Asset ID and creates the asset record
        in the Fixed Asset register. Cash-basis: no journal entries are
        posted.

        Provides one new master (Acquisition Method) and the Asset
        Acquisition Request transactional screen with category-specific
        attribute capture. Tier-based approval is provided by the separate
        add-on module tbip_asset_acquisition_tier_validation.

        MERGED IN:
          - Asset Registry from Projects: create an asset.asset from a
            capital project, WIP (payment-tracking) or closure
            (single-shot) per project, plus maintenance/repair/extension
            linking to a parent project's asset.
          - Asset Registry from Receipts: auto-create asset.asset records
            when incoming stock receipts are validated, with per-unit
            fan-out and cost distribution driven by the product's
            is_fixed_asset flag.
    ''',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_assets',
        'tbip_base',
        'tbip_project',
        'account',
        'stock',
        'tbip_purchase_extension',
        'tbip_project_tier_validation',
        'tbip_partner_tier_validation'
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/sequences.xml',
        'data/acquisition_method_data.xml',
        'views/acquisition_method_views.xml',
        'views/asset_acquisition_request_views.xml',
        'views/asset_asset_project_views.xml',
        'views/asset_views.xml',
        'data/menus.xml',
        # merged from tbip_asset_registry_from_project
        'views/project_views.xml',
        # merged from tbip_asset_registry_from_receipt
        'views/stock_picking_views.xml',
        'views/asset_asset_receipt_views.xml',
        'views/account_analytic_account_views.xml',
        'views/account_move_views.xml',
    ],
    'images': 'tbip_account_asset_acquisition/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
