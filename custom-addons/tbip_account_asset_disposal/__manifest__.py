{
    'name': 'ImpactPRO Asset Disposal',
    'version': '18.0.0.2',
    'category': 'Accounting/Accounting',
    'summary': 'Asset disposal as an approvable transaction',
    'description': '''
        Asset Disposal process for ImpactPRO IFMIS.

        Replaces the inline Dispose wizard with a proper transactional
        model (asset.dispose): create a disposal record against a registry
        asset, route it through approval, and on approval dispose the asset
        (state + carrying reversal, no journal in cash-basis). Each asset
        shows its approved disposals via a smart button. Authorization
        documents can be attached.

        Tier-based approval is provided by the separate add-on module
        tbip_asset_disposal_tier_validation.
    ''',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'tbip_account_assets',
        'tbip_base',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/sequences.xml',
        'views/asset_dispose_views.xml',
        'views/asset_views.xml',
        'data/menus.xml',
    ],
    'images': 'tbip_account_asset_disposal/static/description/icon.png',
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
